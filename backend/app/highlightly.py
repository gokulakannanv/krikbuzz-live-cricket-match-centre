"""Server-side client for the direct Highlightly Cricket API."""
import os
import requests

BASE_URL = "https://cricket.highlightly.net"

class HighlightlyError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code

def _get(path: str, params: dict | None = None):
    api_key = os.getenv("HIGHLIGHTLY_API_KEY", "").strip()
    if not api_key:
        raise HighlightlyError("Highlightly is not configured. Add HIGHLIGHTLY_API_KEY to backend/.env and restart the backend.", 503)
    try:
        response = requests.get(BASE_URL + path, headers={"x-rapidapi-key": api_key}, params=params or {}, timeout=12)
    except requests.RequestException:
        raise HighlightlyError("Could not connect to Highlightly. Please try again shortly.", 502)
    if response.status_code in (401, 403):
        raise HighlightlyError("Highlightly rejected the API key. Check that it is active and belongs to your direct Highlightly account.", 502)
    if response.status_code == 429:
        raise HighlightlyError("Highlightly request quota or rate limit reached. Check your API plan.", 429)
    if not response.ok:
        raise HighlightlyError(f"Highlightly returned HTTP {response.status_code}.", 502)
    try:
        return response.json()
    except ValueError:
        raise HighlightlyError("Highlightly returned an unexpected response.", 502)

def get_matches(match_date: str, timezone: str = "Asia/Kolkata"):
    payload = _get("/matches", {"date": match_date, "timezone": timezone, "limit": 100, "offset": 0})
    if isinstance(payload, list):
        return {"matches": payload, "pagination": None, "plan": None}
    return {"matches": payload.get("data", []), "pagination": payload.get("pagination"), "plan": payload.get("plan")}

def get_match(match_id: str):
    if not match_id.isdigit():
        raise HighlightlyError("Invalid Highlightly match ID.", 400)
    payload = _get(f"/matches/{match_id}")
    return payload[0] if isinstance(payload, list) and payload else ({} if isinstance(payload, list) else payload)
