import json
import os
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from app.ai.services import ChatService
from app.catalog.models import Category, Device


def reply(content):
    return Mock(choices=[Mock(message=Mock(content=content))])


@patch.dict(os.environ, AI_RETRIEVAL_MODE="category", AI_SELECTOR_MODEL="selector")
@patch("app.ai.generator.OpenAI")
@patch("app.ai.services.EmbeddingService.create")
class RetrievalTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create(username="retrieval-test")
        self.a = Category.objects.create(name="A")
        self.b = Category.objects.create(name="B")
        Device.objects.bulk_create([
            Device(name="One", category=self.a, doc_text="DOC_ONE", is_available=True),
            Device(name="Two", category=self.b, doc_text="DOC_TWO", is_available=True),
            Device(name="Hidden", category=self.a, is_available=False),
            Device(name="Other", is_available=True),
        ])
        self.pk = Device.objects.get(name="Two").pk

    def test_catalog(self, embed, api):
        create = api.return_value.chat.completions.create
        create.side_effect = [
            reply(json.dumps({"domain": "catalog", "ids": [self.a.pk, self.b.pk]})),
            reply(json.dumps({"ids": [self.pk, self.pk]})),
            reply("Two"),
        ]
        result = ChatService().chat(self.user, "Что подходит для проекта?")
        embed.assert_not_called()
        first, second, final = [call.kwargs for call in create.call_args_list]
        self.assertEqual(first["model"], "selector")
        self.assertEqual(second["model"], "selector")
        data = second["messages"][-1]["content"]
        self.assertEqual([row[2] for row in json.loads(data)["devices"]], ["One", "Two"])
        self.assertNotIn("DOC_", data)
        prompt = final["messages"][-1]["content"]
        self.assertIn("DOC_TWO", prompt)
        self.assertNotIn("DOC_ONE", prompt)
        self.assertEqual(result["messages"][-1]["sources"], [{"id": self.pk, "name": "Two"}])

    def test_reject_device_outside_category(self, embed, api):
        api.return_value.chat.completions.create.side_effect = [
            reply(json.dumps({"domain": "catalog", "ids": [self.a.pk]})),
            reply(json.dumps({"ids": [self.pk]})),
        ]
        with self.assertRaises(ChatService.AIProviderError):
            ChatService().chat(self.user, "Подбери устройство")
        embed.assert_not_called()
        self.assertFalse(self.user.chats.exists())

    def test_service_skips_device_selection(self, embed, api):
        create = api.return_value.chat.completions.create
        create.side_effect = [reply('{"domain":"service","ids":[]}'), reply("Корзина")]
        ChatService().chat(self.user, "Как оформить заявку?")
        self.assertEqual(create.call_count, 2)
        embed.assert_not_called()

    def test_legacy(self, embed, api):
        api.return_value.chat.completions.create.return_value = reply("Ответ")
        with patch.dict(os.environ, AI_RETRIEVAL_MODE="legacy"), patch(
            "app.ai.services.QueryAnalyzer.analyze",
            return_value={"domain": "service", "score": 1, "details": {}},
        ):
            ChatService().chat(self.user, "Правила")
        embed.assert_called_once_with("Правила")
        api.return_value.chat.completions.create.assert_called_once()
