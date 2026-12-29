import json
import logging
import os
from time import perf_counter
from uuid import uuid4

from openai import OpenAI
from django.conf import settings

from app.ai.prompts import GENERATOR_PROMPT

logger = logging.getLogger(__name__)


class Generator:
    def __init__(self, chat_id=None):
        target = os.getenv("AI_TRACE", "").strip().lower()
        self.trace = target in {"all", "1", "true"} or (chat_id is not None and target == str(chat_id))
        self.trace_id = f"{chat_id}/{uuid4().hex[:12]}"
        self.client = OpenAI(api_key=settings.AI_API_KEY,base_url=settings.AI_BASE_URL,)

    def complete(self, stage, **request):
        if not self.trace:
            return self.client.chat.completions.create(**request)

        prefix = f"AI TRACE {self.trace_id} {stage}"
        logger.info("%s REQUEST %s", prefix, json.dumps(request, ensure_ascii=False))
        start = perf_counter()
        try:
            response = self.client.chat.completions.create(**request)
        except Exception as exc:
            logger.warning("%s ERROR %.2fs %s", prefix, perf_counter() - start, type(exc).__name__)
            raise
        choice = response.choices[0]
        usage = getattr(response, "usage", None)
        logger.info(
            "%s RESPONSE %.2fs tokens_in=%s tokens_out=%s finish=%s %s",
            prefix, perf_counter() - start, getattr(usage, "prompt_tokens", None),
            getattr(usage, "completion_tokens", None), getattr(choice, "finish_reason", None),
            json.dumps(choice.message.content, ensure_ascii=False),
        )
        return response

    def generate(self, question: str, context: str, history: list) -> str:
        messages = [
            {"role": "system","content": GENERATOR_PROMPT,}
        ]

        messages.extend(
            {
                "role": message["role"],
                "content": message["content"],
            }
            for message in history
        )
        messages.append(
            {
                "role": "user",
                "content": (
                    f"Контекст об оборудовании:\n{context}\n\n"
                    f"Вопрос пользователя:\n{question}"
                ),
            }
        )

        response = self.complete(
            "3.answer",
            model=settings.AI_MODEL,
            messages=messages,
            temperature=0.3,
        )

        return response.choices[0].message.content
