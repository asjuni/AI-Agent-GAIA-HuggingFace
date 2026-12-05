import json
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from fastapi import HTTPException

from backend import main


class BackendAPITests(unittest.TestCase):
    def setUp(self):
        with main._limits_lock:
            main._rate_history.clear()
        self.client = TestClient(main.app)

    def test_health_endpoint(self):
        response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_static_space_origin_passes_run_preflight(self):
        response = self.client.options(
            "/api/run",
            headers={
                "Origin": main.STATIC_SPACE_ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers["access-control-allow-origin"],
            main.STATIC_SPACE_ORIGIN,
        )

    @patch("backend.main.GaiaClient")
    def test_questions_endpoint_uses_gaia_client(self, client_class):
        expected = [{"task_id": "task-1", "question": "Question test"}]
        client_class.return_value.get_questions.return_value = expected

        response = self.client.get("/api/questions")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)

    @patch.dict(os.environ, {"GAIA_ALLOWED_USERNAME": "owner"})
    @patch("backend.main._verify_turnstile")
    @patch("backend.main._get_questions")
    @patch("backend.main.build_agent", return_value=object())
    @patch("backend.main.answer_question", return_value="Réponse test")
    def test_run_stream_returns_answers(
        self, answer_question, _build_agent, get_questions, _verify_turnstile
    ):
        get_questions.return_value = [
            {"task_id": "task-1", "question": "Question test"}
        ]

        response = self.client.post(
            "/api/run",
            json={"username": "owner", "turnstile_token": "captcha"},
        )

        self.assertEqual(response.status_code, 200)
        events = [
            json.loads(line.removeprefix("data: "))
            for line in response.text.splitlines()
            if line.startswith("data: ")
        ]
        self.assertEqual([event["type"] for event in events], [
            "started", "progress", "complete"
        ])
        self.assertEqual(
            events[-1]["answers"],
            [{"task_id": "task-1", "submitted_answer": "Réponse test"}],
        )
        answer_question.assert_called_once()

    @patch.dict(
        os.environ,
        {
            "GAIA_ALLOWED_USERNAME": "owner",
            "GAIA_AGENT_CODE_URL": "https://huggingface.co/spaces/owner/demo/tree/main",
        },
    )
    @patch("backend.main._verify_turnstile")
    @patch("backend.main._get_questions")
    @patch("backend.main.GaiaClient")
    def test_submit_sends_answers_to_gaia_client(
        self, client_class, get_questions, _verify_turnstile
    ):
        expected = [{"task_id": "task-1", "question": "Question test"}]
        get_questions.return_value = expected
        client_class.return_value.submit.return_value = {
            "score": 100,
            "correct_count": 1,
            "total_attempted": 1,
        }

        response = self.client.post(
            "/api/submit",
            json={
                "username": "owner",
                "turnstile_token": "captcha",
                "answers": [{"task_id": "task-1", "submitted_answer": "Réponse"}],
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["score"], 100)
        client_class.return_value.submit.assert_called_once_with(
            "owner",
            "https://huggingface.co/spaces/owner/demo/tree/main",
            [{"task_id": "task-1", "submitted_answer": "Réponse"}],
        )

    @patch.dict(os.environ, {"GAIA_ALLOWED_USERNAME": "owner"})
    def test_run_rejects_another_username_before_captcha(self):
        response = self.client.post(
            "/api/run",
            json={"username": "someone-else", "turnstile_token": "captcha"},
        )

        self.assertEqual(response.status_code, 403)

    def test_submit_rejects_blank_answers(self):
        response = self.client.post(
            "/api/submit",
            json={
                "username": "owner",
                "turnstile_token": "captcha",
                "answers": [{"task_id": "task-1", "submitted_answer": "  "}],
            },
        )

        self.assertEqual(response.status_code, 422)

    @patch.dict(os.environ, {"TURNSTILE_SECRET_KEY": "test-secret"})
    @patch("backend.main.requests.post")
    def test_turnstile_rejects_success_without_matching_hostname(self, post):
        post.return_value.json.return_value = {"success": True}

        with self.assertRaises(HTTPException) as error:
            main._verify_turnstile("captcha", "https://example.hf.space")

        self.assertEqual(error.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
