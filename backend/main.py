from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from dotenv import load_dotenv

load_dotenv()

from agent.file_utils import read_file_as_text
from agent.gaia_agent import answer_question, build_agent
from agent.gaia_api import GaiaAPIError, GaiaClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

API_URL = os.getenv("GAIA_API_URL", "https://agents-course-unit4-scoring.hf.space")
TURNSTILE_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
MAX_ANSWERS = 20
MAX_ANSWER_LENGTH = 2000
RATE_WINDOW_SECONDS = 60 * 60
MAX_RUNS_PER_WINDOW = 10
MAX_SUBMISSIONS_PER_WINDOW = 3
STATIC_SPACE_ORIGIN = "https://yameundjeu-ai-agent-gaia.static.hf.space"


def configured_origins() -> list[str]:
    values = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:8000,http://127.0.0.1:8000",
    )
    origins = [
        origin.strip().rstrip("/")
        for origin in values.split(",")
        if origin.strip()
    ]
    if STATIC_SPACE_ORIGIN not in origins:
        origins.append(STATIC_SPACE_ORIGIN)
    return origins


app = FastAPI(title="GAIA Agent API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=configured_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

_run_lock = threading.Lock()
_limits_lock = threading.Lock()
_rate_history: dict[str, deque[float]] = defaultdict(deque)
_question_cache_lock = threading.Lock()
_question_cache: tuple[float, list[dict[str, Any]]] | None = None


class HumanCheck(BaseModel):
    turnstile_token: str = Field(min_length=1, max_length=2048)
    username: str = Field(min_length=1, max_length=96)

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        value = value.strip()
        if not value or any(ord(char) < 32 for char in value):
            raise ValueError("Nom d'utilisateur invalide.")
        return value


class SubmittedAnswer(BaseModel):
    task_id: str = Field(min_length=1, max_length=64)
    submitted_answer: str = Field(min_length=1, max_length=MAX_ANSWER_LENGTH)

    @field_validator("submitted_answer")
    @classmethod
    def require_nonblank_answer(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Les réponses vides ne peuvent pas être soumises.")
        return value


class SubmitRequest(HumanCheck):
    answers: list[SubmittedAnswer] = Field(min_length=1, max_length=MAX_ANSWERS)

    @field_validator("answers")
    @classmethod
    def require_unique_task_ids(
        cls, answers: list[SubmittedAnswer]
    ) -> list[SubmittedAnswer]:
        task_ids = [answer.task_id for answer in answers]
        if len(task_ids) != len(set(task_ids)):
            raise ValueError("La liste contient des task_id en double.")
        return answers


def _require_owner(username: str) -> None:
    allowed_username = os.getenv("GAIA_ALLOWED_USERNAME", "").strip()
    if not allowed_username:
        raise HTTPException(
            status_code=503,
            detail="Le nom d'utilisateur autorisé n'est pas configuré côté serveur.",
        )
    if username.casefold() != allowed_username.casefold():
        raise HTTPException(status_code=403, detail="Nom d'utilisateur non autorisé.")


def _check_rate_limit(key: str, limit: int) -> None:
    now = time.monotonic()
    with _limits_lock:
        history = _rate_history[key]
        while history and now - history[0] >= RATE_WINDOW_SECONDS:
            history.popleft()
        if len(history) >= limit:
            raise HTTPException(
                status_code=429,
                detail="Limite d'utilisation atteinte. Réessayez plus tard.",
                headers={"Retry-After": str(int(RATE_WINDOW_SECONDS - (now - history[0])))},
            )
        history.append(now)


def _verify_turnstile(token: str, expected_origin: str | None = None) -> None:
    secret = os.getenv("TURNSTILE_SECRET_KEY", "").strip()
    if not secret:
        raise HTTPException(
            status_code=503,
            detail="La vérification anti-abus n'est pas configurée côté serveur.",
        )
    try:
        response = requests.post(
            TURNSTILE_URL,
            data={"secret": secret, "response": token},
            timeout=10,
        )
        response.raise_for_status()
        result = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Turnstile verification request failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Le service de vérification est temporairement indisponible.",
        ) from exc

    if not result.get("success"):
        raise HTTPException(status_code=403, detail="Vérification anti-abus refusée.")

    hostname = result.get("hostname")
    if expected_origin:
        expected_host = urlparse(expected_origin).hostname
        if (
            not expected_host
            or not isinstance(hostname, str)
            or hostname.casefold() != expected_host.casefold()
        ):
            raise HTTPException(
                status_code=403,
                detail="Le domaine de la vérification ne correspond pas au site.",
            )


def _get_questions() -> list[dict[str, Any]]:
    global _question_cache
    now = time.monotonic()
    with _question_cache_lock:
        if _question_cache and now < _question_cache[0]:
            return _question_cache[1]
    try:
        questions = GaiaClient(API_URL).get_questions()
    except GaiaAPIError as exc:
        logger.warning("GAIA questions endpoint failed: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="Impossible de récupérer les questions auprès de l'API GAIA.",
        ) from exc
    if not all(
        isinstance(question, dict)
        and question.get("task_id") is not None
        and question.get("question")
        for question in questions
    ):
        raise HTTPException(
            status_code=502,
            detail="L'API GAIA a renvoyé un format de question inattendu.",
        )
    with _question_cache_lock:
        _question_cache = (time.monotonic() + 300, questions)
    return questions


def _event(event_type: str, **payload: Any) -> str:
    data = json.dumps({"type": event_type, **payload}, ensure_ascii=False)
    return f"data: {data}\n\n"


def _file_context(
    client: GaiaClient, question: dict[str, Any], directory: Path
) -> tuple[str, str | None]:
    file_name = question.get("file_name")
    if not file_name:
        return "", None

    task_id = str(question["task_id"])
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", task_id):
        return "", "Identifiant de tâche invalide; pièce jointe ignorée."

    suffix = Path(str(file_name)).suffix.lower()
    local_path = directory / f"{task_id}{suffix}"
    try:
        client.download_task_file(task_id, str(local_path))
    except GaiaAPIError:
        return "", f"Pièce jointe {file_name} indisponible auprès de l'API GAIA."

    context = read_file_as_text(str(local_path))
    if context.startswith(("Erreur de lecture", "Type de fichier non pris en charge")):
        return context, f"Lecture partielle ou impossible de la pièce jointe {file_name}."
    if suffix in {".png", ".jpg", ".jpeg", ".webp", ".mp3", ".wav", ".m4a", ".mp4"}:
        return context, f"Le type de fichier {suffix} nécessite un outil multimodal dédié."
    return context, None


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/questions")
def questions() -> list[dict[str, Any]]:
    return _get_questions()


@app.post("/api/run")
def run_agent_stream(payload: HumanCheck, request: Request) -> StreamingResponse:
    _require_owner(payload.username)
    origin = request.headers.get("origin")
    _verify_turnstile(payload.turnstile_token, origin)
    _check_rate_limit(f"run:{payload.username.casefold()}", MAX_RUNS_PER_WINDOW)
    if not _run_lock.acquire(blocking=False):
        raise HTTPException(
            status_code=409,
            detail="Un traitement est déjà en cours. Réessayez après sa fin.",
        )

    try:
        gaia_questions = _get_questions()
        agent = build_agent()
    except HTTPException:
        _run_lock.release()
        raise
    except Exception as exc:
        _run_lock.release()
        logger.exception("Could not initialize the GAIA agent")
        raise HTTPException(
            status_code=503,
            detail="Impossible d'initialiser l'agent. Vérifiez la configuration serveur.",
        ) from exc

    def stream():
        client = GaiaClient(API_URL)
        answers: list[dict[str, str]] = []
        errors: list[dict[str, str]] = []
        warnings: list[dict[str, str]] = []
        total = len(gaia_questions)
        try:
            yield _event("started", total=total)
            with tempfile.TemporaryDirectory(prefix="gaia-run-") as temp_dir:
                for index, question in enumerate(gaia_questions, start=1):
                    task_id = str(question["task_id"])
                    try:
                        file_context, file_warning = _file_context(
                            client, question, Path(temp_dir)
                        )
                        if file_warning:
                            warnings.append(
                                {"task_id": task_id, "message": file_warning}
                            )
                        answer = answer_question(
                            agent,
                            str(question["question"]),
                            file_context,
                        )
                        if not answer:
                            raise ValueError("L'agent a renvoyé une réponse vide.")
                        answers.append(
                            {"task_id": task_id, "submitted_answer": answer}
                        )
                    except Exception as exc:
                        logger.exception("Agent failed for task_id=%s", task_id)
                        errors.append(
                            {"task_id": task_id, "error": type(exc).__name__}
                        )
                        answers.append(
                            {"task_id": task_id, "submitted_answer": ""}
                        )
                    yield _event(
                        "progress",
                        completed=index,
                        total=total,
                        task_id=task_id,
                        answer=answers[-1]["submitted_answer"],
                        error=errors[-1]["error"]
                        if errors and errors[-1]["task_id"] == task_id
                        else None,
                    )
            yield _event(
                "complete",
                answers=answers,
                errors=errors,
                warnings=warnings,
            )
        except Exception as exc:
            logger.exception("GAIA run stream failed")
            yield _event("error", message=f"Le traitement a échoué ({type(exc).__name__}).")
        finally:
            _run_lock.release()

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/submit")
def submit_answers(payload: SubmitRequest, request: Request) -> dict[str, Any]:
    _require_owner(payload.username)
    _verify_turnstile(payload.turnstile_token, request.headers.get("origin"))
    _check_rate_limit(
        f"submit:{payload.username.casefold()}",
        MAX_SUBMISSIONS_PER_WINDOW,
    )

    code_url = os.getenv("GAIA_AGENT_CODE_URL", "").strip()
    parsed_url = urlparse(code_url)
    if (
        parsed_url.scheme != "https"
        or parsed_url.netloc != "huggingface.co"
        or not parsed_url.path.startswith("/spaces/")
    ):
        raise HTTPException(
            status_code=503,
            detail="L'URL publique du Space doit être configurée côté serveur.",
        )

    allowed_task_ids = {str(item["task_id"]) for item in _get_questions()}
    submitted_task_ids = {answer.task_id for answer in payload.answers}
    if submitted_task_ids != allowed_task_ids:
        raise HTTPException(
            status_code=422,
            detail="La soumission doit contenir exactement une réponse pour chaque question GAIA.",
        )

    try:
        result = GaiaClient(API_URL).submit(
            payload.username,
            code_url,
            [
                {
                    "task_id": answer.task_id,
                    "submitted_answer": answer.submitted_answer,
                }
                for answer in payload.answers
            ],
        )
    except GaiaAPIError as exc:
        logger.warning("GAIA submission failed: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="L'évaluateur GAIA a refusé ou n'a pas traité la soumission.",
        ) from exc

    if not isinstance(result, dict):
        raise HTTPException(
            status_code=502,
            detail="L'évaluateur GAIA a renvoyé un format de résultat inattendu.",
        )
    return result
