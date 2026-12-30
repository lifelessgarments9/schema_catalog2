import logging
import os
import re
from django.utils import timezone
from datetime import timedelta
from django.db import transaction
from app.catalog.embedding import EmbeddingService
from app.ai.category_search import CategorySearch
from app.ai.analyzer import QueryAnalyzer
from app.ai.search import DeviceSearcher
from app.ai.context import ContextBuilder
from app.ai.generator import Generator
from app.ai.diagram import build_diagram
from app.ai.memory import EDITS, circuit_context, load_project
from app.ai.models import Chat, ChatMessage
from django.shortcuts import get_object_or_404
from app.ai.prompts import SERVICE_CONTEXT

logger = logging.getLogger(__name__)

class ChatService:
    class MessageNotFound(Exception):
        pass

    class AIProviderError(Exception):
        def __init__(self, *, chat_deleted: bool):
            super().__init__("AI provider error, try again later")
            self.chat_deleted = chat_deleted

    def get_or_create_chat(self, user, chat_id: int | None, title: str = "") -> Chat:
        if chat_id:
            return get_object_or_404(Chat.objects.select_for_update(), pk=chat_id, user=user)
        return Chat.objects.create(user=user, title=title)

    @staticmethod
    def _asks_for_equipment(message):
        text = " ".join(message.casefold().replace("ё", "е").split())
        return bool(re.search(
            r"\b(?:предложи(?:те)?|подбери(?:те)?|(?:по)?советуй(?:те)?|"
            r"(?:по)?рекомендуй(?:те)?|покажи(?:те)?|найди(?:те)?|подскажи(?:те)?|"
            r"ищу|ищем|нуж(?:ен|на|но|ны)|требу(?:ется|ются)|хочу (?:найти|взять|подобрать)|"
            r"есть ли|есть у вас|у вас есть|име(?:ется|ются) ли|в наличии|доступ(?:ен|на|но|ны)|"
            r"(?:можно|где) (?:ли )?(?:взять|найти|арендовать)|для проекта|"
            r"что (?:подойдет|выбрать|взять|посоветуешь|посоветуете|предлагаете)|"
            r"(?:можешь|можете) (?:подобрать|посоветовать|предложить|найти|показать))\b",
            text,
        ))

    def _legacy_search(self, message, chat_id):
        query_embedding = EmbeddingService.create(message)
        analysis = QueryAnalyzer().analyze(query_embedding)
        searcher = DeviceSearcher()
        domain = analysis["domain"]
        scored_devices = []
        if domain == "catalog" or self._asks_for_equipment(message):
            scored_devices = searcher.match_names(message)
            if scored_devices:
                domain = "catalog"
        logger.info(
            "AI query analysis: chat_id=%s domain=%s score=%s details=%s route=%s name_hits=%d",
            chat_id,
            analysis["domain"],
            analysis["score"],
            analysis["details"],
            domain,
            len(scored_devices),
        )

        if domain == "catalog" and not scored_devices:
            scored_devices = searcher.search(query_embedding)
        return domain, scored_devices, analysis["domain"]

    def chat(self, user, message: str, chat_id: int | None = None, diagram: bool = False) -> dict:
        now = timezone.now()

        with transaction.atomic():
            user = type(user).objects.select_for_update().get(pk=user.pk)
            if user.ai_requests <= 0:
                if user.ai_restore_at and now < user.ai_restore_at:
                    raise PermissionError("Daily request limit exceeded")
                user.ai_requests = 5
                user.ai_restore_at = None
                user.save(update_fields=["ai_requests", "ai_restore_at"])

        title = message[:30]
        if len(message) > 30: title += "..."
        with transaction.atomic():
            chat = self.get_or_create_chat(user, chat_id, title=title)
            user_message = chat.messages.create(role="user", content=message)

        try:
            generator = Generator(chat_id=chat.pk)
            memory, messages, parts, scored_devices = load_project(chat, user_message, generator)
            if memory["intent"] != "new":
                domain, quota_domain = memory["domain"], memory["quota"]
            elif os.getenv("AI_RETRIEVAL_MODE", "legacy").strip().lower() == "category":
                domain, scored_devices = CategorySearch(generator).search(message, messages)
                quota_domain = domain
            else:
                domain, scored_devices, quota_domain = self._legacy_search(message, chat.pk)
            memory.update(domain=domain, quota=quota_domain)
            sources = [{"id": device.pk, "name": device.name} for device, _score in scored_devices]
            if domain == "catalog":
                context = ContextBuilder().build(scored_devices)
                if memory["intent"] != "new":
                    context += circuit_context(memory, parts, sources)
            else:
                context = SERVICE_CONTEXT if domain == "service" else ""

            logger.info(
                "AI context: chat_id=%s intent=%s history=%d results=%s",
                chat.pk, memory["intent"], len(messages),
                [(device.pk, score) for device, score in scored_devices],
            )
            answer = generator.generate(message, context, messages)
            if not answer or not answer.strip():
                raise ValueError("Empty assistant response")

            drawing = None
            if (diagram or memory.get("draw")) and domain == "catalog":
                edits = [edit["intent"] for edit in memory.get("pending", [])]
                if memory["intent"] in EDITS:
                    edits.append(memory["intent"])
                drawing = build_diagram(
                    generator, message, answer, context, sources,
                    editing=bool(parts),
                    extending=parts if set(edits) == {"add"} else (),
                )
            if drawing and drawing.get("parts"):
                memory["pending"] = []
            elif domain == "catalog" and memory["intent"] in EDITS:
                edit = {"intent": memory["intent"], "request": message[:350]}
                memory["pending"] = (memory["pending"] + [edit])[-3:]

            with transaction.atomic():
                assistant_message = chat.messages.create(
                    role="assistant", content=answer, sources=sources, diagram=drawing, memory=memory,
                )
                chat.save(update_fields=["updated_at"])

                if quota_domain == "general":
                    locked_user = type(user).objects.select_for_update().get(pk=user.pk)
                    locked_user.ai_requests -= 1
                    if locked_user.ai_requests == 0:
                        locked_user.ai_restore_at = now + timedelta(hours=24)
                    locked_user.save(update_fields=["ai_requests", "ai_restore_at"])
        except Exception as error:
            logger.warning(
                "Assistant request failed: %s (HTTP %s, request_id=%s)",
                type(error).__name__, getattr(error, "status_code", None), getattr(error, "request_id", None),
            )
            with transaction.atomic():
                failed_chat = Chat.objects.select_for_update().filter(pk=chat.pk).first()
                user_message.delete()
                chat_deleted = failed_chat is None or not failed_chat.messages.exists()
                if failed_chat and chat_deleted:
                    failed_chat.delete()
            raise ChatService.AIProviderError(chat_deleted=chat_deleted) from error

        return {
            "chat_id": chat.pk,
            "messages": [
                {
                    "id": user_message.pk,
                    "role": "user",
                    "content": message,
                },
                {
                    "id": assistant_message.pk,
                    "role": "assistant",
                    "content": answer,
                    "sources": assistant_message.sources,
                    "diagram": assistant_message.diagram,
                },
            ],
        }

    def get_chats(self, user):
        return Chat.objects.filter(user=user).order_by("-updated_at")


    def get_chat_messages(self, user, chat_id: int):
        chat = get_object_or_404(Chat,pk=chat_id, user=user)
        return chat.messages.all()

    def delete_chat(self, user, chat_id: int) -> None:
        Chat.objects.filter(pk=chat_id, user=user).delete()

    @staticmethod
    def delete_message(user, message_id: int) -> None:
        message = ChatMessage.objects.filter(pk=message_id,chat__user=user,).first()
        if not message: raise ChatService.MessageNotFound
        message.delete()
