# Krikbuzz Live 🏏

A real-time cricket match centre starter built with **React + Vite**, **FastAPI**, **WebSockets**, and **SQLite**. It includes an always-live demo simulator, fan predictions, leaderboard, fan chat, AI match chat and tactical recommendations.

## Features

- Live ball-by-ball feed over WebSockets, with reconnect/replay from the last sequence number.
- Highlightly live fixtures and score summaries through a secure backend integration (refreshes every 60 seconds).
- Match detail scorecards and innings statistics from Highlightly.
- Demo simulator generates a delivery approximately every 2.5 seconds.
- JWT authentication with fan/admin roles.
- Prediction buckets for each upcoming over; correct predictions earn 10 points when the over completes.
- Persistent fan chat, basic text moderation, optional Gemini moderation and rate limiting.
- AI match chat grounded in current innings data, with a deterministic fallback when Gemini is not configured.
- Batting, bowling and match recommendations based on live match state.
- Match summary, score, run rate, wickets, leaderboard and REST API documentation.

## Requirements

- Python 3.10+
- Node.js 18+

## Start the backend

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# Optional: copy .env.example to .env and configure values
uvicorn app.main:app --reload --port 8000
```

## Start the frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Interactive API docs are at http://localhost:8000/docs.

## Demo admin

- Email: `admin@krikbuzz.local`
- Password: `Admin123!`

This account is seeded for local demonstration only. Change/remove it before deploying publicly.

## Optional Gemini AI

Copy `backend/.env.example` to `backend/.env` and set:

```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-2.5-flash
HIGHLIGHTLY_API_KEY=your_direct_highlightly_api_key
```

Restart FastAPI after setting the key. Without it, AI chat and recommendations use local data-driven fallback responses. Never commit `.env` or expose the API key in frontend code.

## Highlightly live cricket data

Create `backend/.env` from `.env.example` and set `HIGHLIGHTLY_API_KEY` to the key from your direct Highlightly account. The backend calls `https://cricket.highlightly.net` with the `x-rapidapi-key` header; the key is never sent to the browser. The dashboard loads fixtures and score summaries for the current India date and refreshes every 60 seconds. Select a fixture to load its match detail and innings scorecard.

API routes: `GET /api/highlightly/matches?date=YYYY-MM-DD&timezone=Asia/Kolkata` and `GET /api/highlightly/matches/{id}`. The fixtures endpoint provides general match information and score summaries; it is not a ball-by-ball commentary feed. Keep the simulator as a separate demo for predictions/chat until a provider delivery feed is added.

## Main API routes

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/health` | Health and AI configuration status |
| POST | `/api/auth/signup` | Create fan account |
| POST | `/api/auth/login` | Login and receive JWT |
| GET | `/api/matches` | List demo match |
| GET | `/api/matches/{id}/balls?since=0` | Ball feed / replay |
| GET | `/api/matches/{id}/summary` | Current innings score summary |
| WS | `/ws?matchId=demo&since=0` | Live ball and chat updates |
| POST | `/api/matches/{id}/predictions` | Submit next-over prediction (JWT) |
| GET | `/api/matches/{id}/leaderboard` | Prediction points |
| GET | `/api/matches/{id}/chat` | Chat history |
| POST | `/api/matches/{id}/chat` | Send fan message (JWT) |
| POST | `/api/matches/{id}/ai/chat` | Ask AI match assistant (JWT) |
| POST | `/api/matches/{id}/ask` | Compatibility alias for AI chat (JWT) |
| GET | `/api/matches/{id}/recommendations` | Match strategy recommendations |
| POST | `/api/matches/{id}/simulate` | Add one delivery (admin JWT) |

## Production checklist

This repository is a development/demo implementation, not a production cricket data service. Before launch:

- Replace the simulated feed with a licensed, authoritative cricket data provider.
- Use PostgreSQL and Redis/pub-sub for multiple API workers and WebSocket fan-out.
- Configure strong secrets, HTTPS/WSS, secure deployment secrets and stricter CORS.
- Add robust innings, extras, strike rotation, dismissal, DLS and super-over rules.
- Add persistent rate limiting, audit/moderation review and abuse reporting.
- Add tests, observability, backups and provider/API failure handling.
- Treat AI output as assistive commentary, not verified match data; validate AI-generated claims against the source feed.
