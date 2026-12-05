"""Lecture prudente des pièces jointes utilisées par certaines questions GAIA."""
from pathlib import Path

def read_file_as_text(path: str, max_chars: int = 12000) -> str:
    p = Path(path)
    if not p.exists():
        return f"Fichier introuvable : {path}"
    suffix = p.suffix.lower()
    try:
        if suffix in {".txt", ".md", ".csv", ".json", ".html", ".xml", ".py"}:
            return p.read_text(encoding="utf-8", errors="replace")[:max_chars]
        if suffix == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(str(p))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            return text[:max_chars] or "Aucun texte extractible dans ce PDF."
        if suffix in {".xlsx", ".xls"}:
            import pandas as pd
            sheets = pd.read_excel(p, sheet_name=None)
            chunks = []
            for name, frame in sheets.items():
                chunks.append(f"Feuille : {name}\n{frame.head(100).to_string(index=False)}")
            return "\n\n".join(chunks)[:max_chars]
        if suffix in {".png", ".jpg", ".jpeg", ".webp"}:
            return "Cette pièce jointe est une image. Une capacité de vision est nécessaire pour l'analyser."
        if suffix in {".mp3", ".wav", ".m4a", ".mp4"}:
            return "Cette pièce jointe est un média audio/vidéo. Une transcription est nécessaire pour l'analyser."
        return f"Type de fichier non pris en charge automatiquement : {suffix}"
    except Exception as exc:
        return f"Erreur de lecture du fichier : {exc}"
