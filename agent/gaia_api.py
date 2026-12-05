"""Client de l'API officielle du projet final Hugging Face Agents Course."""
from __future__ import annotations

import requests
from typing import Any

DEFAULT_BASE_URL = "https://agents-course-unit4-scoring.hf.space"


class GaiaAPIError(RuntimeError):
    pass


class GaiaClient:
    def __init__(self, base_url: str = DEFAULT_BASE_URL, timeout: int = 60):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()

    def _request(self, method: str, path: str, **kwargs) -> Any:
        url = f"{self.base_url}{path}"
        try:
            response = self.session.request(method, url, timeout=self.timeout, **kwargs)
            response.raise_for_status()
        except requests.RequestException as exc:
            detail = ""
            if getattr(exc, "response", None) is not None:
                detail = f" — réponse API : {exc.response.text[:1000]}"
            raise GaiaAPIError(f"Erreur lors de l'appel à {path}: {exc}{detail}") from exc
        if not response.content:
            return {}
        content_type = response.headers.get("content-type", "")
        return response.json() if "json" in content_type else response.content

    def get_questions(self) -> list[dict]:
        data = self._request("GET", "/questions")
        if isinstance(data, dict):
            # L'API peut envelopper la liste dans une clé.
            for key in ("questions", "data", "items", "results"):
                if isinstance(data.get(key), list):
                    return data[key]
        if isinstance(data, list):
            return data
        raise GaiaAPIError(f"Format inattendu pour /questions : {type(data).__name__}")

    def get_random_question(self) -> dict:
        data = self._request("GET", "/random-question")
        if isinstance(data, dict) and isinstance(data.get("question"), dict):
            return data["question"]
        if isinstance(data, dict):
            return data
        raise GaiaAPIError("Format inattendu pour /random-question")

    def download_task_file(self, task_id: str, destination: str):
        import os
        os.makedirs(os.path.dirname(destination) or ".", exist_ok=True)
        data = self._request("GET", f"/files/{task_id}")
        if isinstance(data, bytes):
            with open(destination, "wb") as f:
                f.write(data)
            return destination
        # Certaines API renvoient un JSON avec une URL ou un contenu encodé.
        if isinstance(data, dict):
            url = data.get("url") or data.get("file_url") or data.get("download_url")
            if url:
                response = self.session.get(url, timeout=self.timeout)
                response.raise_for_status()
                with open(destination, "wb") as f:
                    f.write(response.content)
                return destination
            raise GaiaAPIError(f"L'API a renvoyé des métadonnées sans URL de fichier : {data}")
        raise GaiaAPIError("Impossible d'interpréter le fichier retourné par l'API.")

    def submit(self, username: str, agent_code: str, answers: list[dict]) -> Any:
        payload = {
            "username": username,
            "agent_code": agent_code,
            "answers": answers,
        }
        return self._request("POST", "/submit", json=payload)
