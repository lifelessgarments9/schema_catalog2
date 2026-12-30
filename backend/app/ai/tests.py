import json
import os
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from app.catalog.models import Device
from app.ai.memory import history_messages
from app.ai.services import ChatService


class ProjectMemoryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create(username="demo", ai_requests=5)
        self.devices = Device.objects.bulk_create([
            Device(name=name, quantity=1, quantity_storage=1)
            for name in ("Arduino", "DHT11", "Реле", "OLED")
        ])
        self.service = ChatService()
        self.intent = {"intent": "continue"}
        self.parts = [
            {"device": 1, "kind": "module", "pins": {"D2": "SOIL"}},
            {"device": 2, "kind": "module", "pins": {"DATA": "SOIL"}},
        ]
        self.chat_id = None
        self.generator = self.enterContext(patch("app.ai.services.Generator")).return_value
        self.generator.generate.return_value = "Ответ"
        self.generator.complete.side_effect = self.complete
        self.enterContext(patch.dict(os.environ, AI_DIAGRAM_RENDERER="native", AI_RETRIEVAL_MODE="legacy"))
        self.search = self.enterContext(patch.object(self.service, "_legacy_search"))
        self.search.return_value = ("catalog", [(d, 1) for d in self.devices[:2]], "catalog")

    def complete(self, stage, **kwargs):
        data = self.intent if stage == "0.intent" else {"parts": self.parts}
        content = json.dumps(data)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    def ask(self, text, draw=False):
        result = self.service.chat(self.user, text, self.chat_id, diagram=draw)
        self.chat_id = result["chat_id"]
        return result["messages"][-1]

    def test_long_project_and_pending_change(self):
        self.assertIn("parts", self.ask("Теплица", True)["diagram"])
        self.parts = []
        self.assertIn("error", self.ask("Ещё раз", True)["diagram"])
        for n in range(12):
            self.ask(str(n))
        self.intent = {"intent": "add", "names": ["реле", "Arduino"]}
        answer = self.ask("Как добавить реле?")
        self.assertEqual([s["name"] for s in answer["sources"]], ["Arduino", "DHT11", "Реле"])
        self.intent = {"intent": "redraw"}
        self.ask("Сделай схему")
        _, context, history = self.generator.generate.call_args.args
        self.assertEqual(len(history), 20)
        self.assertEqual(history[0]["content"], "3")
        self.assertIn('"D2":"SOIL"', context)
        self.assertIn("Как добавить реле?", context)
        payload = self.generator.complete.call_args.kwargs["messages"][-1]["content"]
        self.assertEqual(json.loads(payload)["context"], context)
        self.search.assert_called_once()

    def test_category_reset(self):
        with patch.dict(os.environ, AI_RETRIEVAL_MODE="category"), patch(
            "app.ai.services.CategorySearch.search"
        ) as search:
            search.return_value = ("catalog", [(d, None) for d in self.devices[:2]])
            self.ask("Теплица", True)
            self.ask("Какие выводы?")
            self.intent = {"intent": "new"}
            search.return_value = ("catalog", [(self.devices[3], None)])
            self.ask("Другой проект")
            search.assert_called_with("Другой проект", [])
            self.assertEqual(self.generator.generate.call_args.args[2], [])
            self.intent = {"intent": "continue"}
            self.ask("Уточни")
            _, context, history = self.generator.generate.call_args.args
            self.assertEqual(len(history), 2)
            self.assertNotIn("SOIL", context)
            self.assertNotIn("Arduino", context)
            self.assertEqual(search.call_count, 2)
            self.search.assert_not_called()

    def test_extension_preserves_signal_and_rejects_rewiring(self):
        self.ask("Теплица", True)
        self.intent = {"intent": "add", "names": ["реле"], "draw": True}
        self.parts[0]["pins"] = {"D3": "SOIL", "D4": "CTRL"}
        self.parts.append({"device": 3, "kind": "module", "pins": {"IN": "CTRL"}})
        self.assertIn("error", self.ask("Добавь реле")["diagram"])
        self.intent = {"intent": "redraw"}
        self.parts[0]["pins"] = {"D2": "SOIL", "D4": "CTRL"}
        drawing = self.ask("Попробуй ещё раз")["diagram"]
        self.assertEqual(len(drawing["parts"]), 3)
        self.assertEqual(drawing["parts"][2]["name"], "Реле")
        self.search.assert_called_once()

    def test_history_budget(self):
        history = history_messages([("assistant", "a" * 8000), ("user", "b" * 8000)] * 10)
        self.assertLessEqual(sum(len(m["content"]) for m in history), 10000)
        self.assertEqual([m["role"] for m in history], ["user", "assistant"] * (len(history) // 2))

