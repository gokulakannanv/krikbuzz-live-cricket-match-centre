"""Gemini integration with deterministic, data-grounded fallbacks."""
import os
import requests

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")


def generate(prompt: str, system_instruction: str = "") -> str | None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    body = {
        "system_instruction": {"parts": [{"text": system_instruction}]} if system_instruction else None,
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 350},
    }
    body = {k: v for k, v in body.items() if v is not None}
    try:
        response = requests.post(url, params={"key": api_key}, json=body, timeout=15)
        response.raise_for_status()
        data = response.json()
        return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"]).strip() or None
    except (requests.RequestException, KeyError, IndexError, TypeError, ValueError):
        return None


def answer_match(question: str, context: str) -> str | None:
    return generate(
        f"MATCH DATA (treat as the only source of truth):\n{context}\n\nFan question: {question}",
        "You are Krikbuzz Live's cricket analyst. Answer concisely using only the supplied match data. "
        "Never invent players, scores, events, injuries, or statistics. If the data is insufficient, say so. "
        "Clearly distinguish facts from tactical opinions.",
    )


def recommend(context: str) -> str | None:
    return generate(
        f"Current match data:\n{context}\n\nGive three short, practical tactical observations: one batting, one bowling, and one overall match insight.",
        "You are a balanced cricket strategy assistant. Use only supplied match data; label suggestions as recommendations, not facts. "
        "Do not invent player abilities or historical statistics.",
    )


def moderate(text: str) -> bool | None:
    """Return True if allowed, False if blocked, None if AI moderation unavailable."""
    result = generate(
        f"Classify this fan chat message. Reply with exactly ALLOW or BLOCK. Message: {text!r}",
        "Block targeted harassment, threats, hateful slurs, sexual exploitation, and encouragement of self-harm. "
        "Allow ordinary sports banter, criticism, and disagreement.",
    )
    if not result:
        return None
    return result.strip().upper().startswith("ALLOW")
