"""Agent smolagents pour répondre aux questions GAIA."""
from __future__ import annotations

import os
from smolagents import CodeAgent, InferenceClientModel, DuckDuckGoSearchTool, VisitWebpageTool, tool


@tool
def calculator(expression: str) -> str:
    """Calcule une expression mathématique simple.

    Args:
        expression: Expression arithmétique à calculer.
    """
    import ast
    import operator as op

    allowed = {
        ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul,
        ast.Div: op.truediv, ast.Pow: op.pow, ast.Mod: op.mod,
        ast.USub: op.neg, ast.UAdd: op.pos,
    }

    def evaluate(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in allowed:
            return allowed[type(node.op)](evaluate(node.left), evaluate(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in allowed:
            return allowed[type(node.op)](evaluate(node.operand))
        raise ValueError("Expression non autorisée")

    try:
        return str(evaluate(ast.parse(expression, mode="eval").body))
    except Exception as exc:
        return f"Calcul impossible : {exc}"


@tool
def search_wikipedia(query: str) -> str:
    """Recherche une information encyclopédique sur Wikipédia.

    Args:
        query: Sujet à rechercher.
    """
    import requests
    from urllib.parse import quote
    url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + quote(query.replace(" ", "_"))
    try:
        r = requests.get(url, headers={"User-Agent": "GAIA-Course-Agent/1.0"}, timeout=20)
        if r.status_code == 404:
            return "Aucune page Wikipédia exacte trouvée."
        r.raise_for_status()
        data = r.json()
        return (data.get("title", "") + "\n" + data.get("extract", ""))[:5000]
    except Exception as exc:
        return f"Recherche Wikipédia indisponible : {exc}"


def build_agent():
    token = os.getenv("HF_TOKEN")
    if not token:
        raise RuntimeError("HF_TOKEN manquant. Ajoute-le dans les Secrets du Space ou dans ton fichier .env.")
    model_id = os.getenv("MODEL_ID", "Qwen/Qwen2.5-72B-Instruct")
    model = InferenceClientModel(
        model_id=model_id,
        token=token,
        timeout=int(os.getenv("MODEL_TIMEOUT_SECONDS", "60")),
        max_tokens=1200,
    )
    tools = [
        DuckDuckGoSearchTool(),
        VisitWebpageTool(),
        search_wikipedia,
        calculator,
    ]
    max_steps = int(os.getenv("MAX_STEPS", "4"))
    if not 1 <= max_steps <= 8:
        raise ValueError("MAX_STEPS doit être compris entre 1 et 8.")
    return CodeAgent(
        tools=tools,
        model=model,
        max_steps=max_steps,
        verbosity_level=1,
        additional_authorized_imports=["json", "re", "datetime", "collections", "statistics"],
    )


def answer_question(agent, question: str, file_context: str = "") -> str:
    prompt = f"""You are an accurate research agent answering a GAIA benchmark question.
Use tools when needed. Verify facts with reliable sources and calculate carefully.
The benchmark uses exact-match evaluation, so return ONLY the shortest correct answer.
Do not include explanations, reasoning, markdown, citations, or the words 'FINAL ANSWER'.
Preserve exact names, dates, units, and requested formatting.

QUESTION:
{question}

ATTACHED FILE CONTEXT (if any):
{file_context[:12000]}

Return only the answer."""
    result = agent.run(prompt)
    answer = str(result).strip()
    for prefix in ("FINAL ANSWER:", "Final answer:", "Answer:"):
        if answer.startswith(prefix):
            answer = answer[len(prefix):].strip()
    return answer.strip().strip('"')
