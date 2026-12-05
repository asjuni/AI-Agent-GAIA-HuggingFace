from __future__ import annotations

import json
import os
from pathlib import Path

import gradio as gr
from dotenv import load_dotenv

from agent.gaia_api import GaiaClient, GaiaAPIError
from agent.gaia_agent import build_agent, answer_question
from agent.file_utils import read_file_as_text

load_dotenv()

API_URL = os.getenv("GAIA_API_URL", "https://agents-course-unit4-scoring.hf.space")
FILES_DIR = Path("gaia_files")
ANSWERS_FILE = Path("answers.json")


def get_code_url():
    explicit = os.getenv("AGENT_CODE_URL", "").strip()
    if explicit:
        return explicit
    space_id = os.getenv("SPACE_ID", "").strip()
    if space_id:
        return f"https://huggingface.co/spaces/{space_id}/tree/main"
    return "À renseigner : URL publique de ton Hugging Face Space (.../tree/main)"


def question_text(q: dict) -> str:
    for key in ("question", "text", "prompt"):
        if q.get(key):
            return str(q[key])
    return json.dumps(q, ensure_ascii=False)


def task_id_of(q: dict) -> str:
    for key in ("task_id", "id", "question_id"):
        if q.get(key) is not None:
            return str(q[key])
    raise ValueError(f"Question sans identifiant de tâche : {q}")


def load_questions():
    try:
        client = GaiaClient(API_URL)
        questions = client.get_questions()
        preview = [{"task_id": task_id_of(q), "question": question_text(q)} for q in questions]
        return questions, f"✅ {len(questions)} questions récupérées depuis l'API du cours.", preview
    except Exception as exc:
        return [], f"❌ Impossible de récupérer les questions : {exc}", []


def run_agent(questions, progress=gr.Progress()):
    if not questions:
        return "Récupère d'abord les questions.", None
    try:
        agent = build_agent()
    except Exception as exc:
        return f"Configuration de l'agent impossible : {exc}", None

    answers = []
    errors = []
    total = len(questions)
    for index, q in enumerate(questions, start=1):
        progress((index - 1) / total, desc=f"Question {index}/{total}")
        try:
            task_id = task_id_of(q)
            question = question_text(q)
            file_context = ""
            # Les métadonnées de fichier peuvent varier selon les questions.
            file_name = q.get("file_name") or q.get("filename") or q.get("file")
            if file_name:
                try:
                    FILES_DIR.mkdir(exist_ok=True)
                    suffix = Path(str(file_name)).suffix or ".bin"
                    local_path = FILES_DIR / f"{task_id}{suffix}"
                    GaiaClient(API_URL).download_task_file(task_id, str(local_path))
                    file_context = read_file_as_text(str(local_path))
                except Exception as file_exc:
                    file_context = f"Un fichier est associé à cette question, mais son téléchargement/lecture a échoué : {file_exc}"
            answer = answer_question(agent, question, file_context)
            answers.append({"task_id": task_id, "submitted_answer": answer})
        except Exception as exc:
            errors.append(f"{q.get('task_id', index)} : {exc}")
            answers.append({"task_id": str(q.get("task_id", q.get("id", index))), "submitted_answer": ""})

    ANSWERS_FILE.write_text(json.dumps(answers, ensure_ascii=False, indent=2), encoding="utf-8")
    preview = "\n".join(f"{a['task_id']}: {a['submitted_answer']}" for a in answers)
    status = f"✅ {len(answers)} réponses générées."
    if errors:
        status += "\nErreurs :\n" + "\n".join(errors)
    return status + "\n\n" + preview, answers


def submit_answers(username, answers):
    if not answers:
        return "Génère d'abord les réponses."
    username = (username or "").strip()
    if not username:
        return "Indique ton nom d'utilisateur Hugging Face."
    code_url = get_code_url()
    if not code_url.startswith("https://huggingface.co/spaces/"):
        return "Déploie d'abord le projet dans un Space public, puis renseigne AGENT_CODE_URL dans les variables du Space."
    try:
        result = GaiaClient(API_URL).submit(username, code_url, answers)
        return "Réponse de l'API :\n" + json.dumps(result, ensure_ascii=False, indent=2)
    except Exception as exc:
        return f"❌ Soumission impossible : {exc}"


def make_ui():
    with gr.Blocks(title="GAIA Agent – Hugging Face Course") as demo:
        state_questions = gr.State([])
        state_answers = gr.State([])
        gr.Markdown(
            "# 🤖 GAIA Agent – Hugging Face Agents Course\n"
            "Agent expérimental pour le projet final Unit 4. "
            "Le seuil de réussite annoncé par le cours est de 30 % sur 20 questions."
        )
        with gr.Row():
            username = gr.Textbox(label="Nom d'utilisateur Hugging Face", placeholder="ex. asjuni")
            gr.Textbox(label="URL du code du Space", value=get_code_url(), interactive=False)
        with gr.Row():
            load_btn = gr.Button("1. Récupérer les 20 questions", variant="primary")
            run_btn = gr.Button("2. Générer les réponses")
        status = gr.Markdown()
        question_preview = gr.JSON(label="Questions récupérées")
        answer_output = gr.Textbox(label="Résultats de l'agent", lines=14)
        submit_btn = gr.Button("3. Soumettre à l'évaluation GAIA", variant="primary")
        submission_output = gr.Textbox(label="Résultat de la soumission", lines=8)

        load_btn.click(load_questions, outputs=[state_questions, status, question_preview])
        run_btn.click(run_agent, inputs=[state_questions], outputs=[answer_output, state_answers])
        submit_btn.click(submit_answers, inputs=[username, state_answers], outputs=[submission_output])

        gr.Markdown(
            "⚠️ Vérifie les réponses avant soumission. L'évaluation utilise une correspondance exacte. "
            "Ne publie jamais ton token HF dans le dépôt."
        )
    return demo


if __name__ == "__main__":
    make_ui().launch(
        server_name="0.0.0.0",
        server_port=int(os.getenv("PORT", "7860")),
    )
