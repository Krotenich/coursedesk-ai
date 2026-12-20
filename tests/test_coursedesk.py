"""Запуск из корня проекта: python -m unittest discover -s tests -v -b"""

import sys
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

# В проекте модули импортируют друг друга из каталога scripts.
sys.path.insert(0, "scripts")
from api import app
from evaluate import calculate_metrics


class TestAPI(unittest.TestCase):
    def setUp(self):
        self.model = self.enterContext(patch("llm.ask_json"))
        self.client = self.enterContext(TestClient(app))

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_version(self):
        response = self.client.get("/version")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"version": "candidate-v5"})

    @patch("agent.open_shop")
    def test_ask_s03(self, open_shop):
        # S03. Модель выбирает действие, текст ответа формирует сам агент.
        message = "Проверьте статус A-107, номер заказа я уже указал."
        self.model.return_value = {
            "plan": [{"question": message, "action": "ask_email", "title": ""}]
        }
        response = self.client.post("/ask", json={"message": message})

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["answer"], "Укажите email, на который оформлен заказ.")
        self.assertEqual(body["version"], app.version)
        self.assertTrue(body["request_id"])
        self.assertEqual(body["request_id"], response.headers["X-Request-ID"])
        open_shop.assert_not_called()

    def test_blank_message(self):
        response = self.client.post("/ask", json={"message": "   "})
        self.assertEqual(response.status_code, 422)
        self.model.assert_not_called()


class TestQualityGate(unittest.TestCase):
    def test_release_threshold(self):
        # Проверяем границу 85% на искусственных результатах без вызовов модели.
        rows = [
            {
                "status": "passed" if i < 51 else "failed",
                "critical": [], "pending": [], "turns": [],
                "input_tokens": 0, "output_tokens": 0, "duration": 0,
            }
            for i in range(60)
        ]
        self.assertTrue(calculate_metrics(rows)["gate_passed"])  # 51 из 60

        rows[50]["status"] = "failed"
        self.assertFalse(calculate_metrics(rows)["gate_passed"])  # 50 из 60
