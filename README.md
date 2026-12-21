# Krikbuzz Live

A real-time cricket match centre starter built with React, Vite, FastAPI, WebSockets and SQLite.

## Features
- Live match dashboard with ball-by-ball updates
- WebSocket feed and automatic demo simulator
- JWT signup/login with fan and admin roles
- Over-run predictions and leaderboard endpoint
- Fan chat with basic moderation and rate limiting
- Match Q&A based on recorded demo deliveries

## Requirements
- Python 3.10+
- Node.js 18+

## Run the backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

## Run the frontend
In another terminal:
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. API docs: http://localhost:8000/docs.

## Demo admin
- Email: `admin@krikbuzz.local`
- Password: `Admin123!`

Change the demo credentials and configure a strong `JWT_SECRET` before any deployment.

## API overview
- `GET /api/health`
- `POST /api/auth/signup`
- `POST /api/auth/login`
- `GET /api/matches`
- `GET /api/matches/{match_id}/balls?since=0`
- `WS /ws?matchId=demo&since=0`
- `POST /api/matches/{match_id}/predictions`
- `GET /api/matches/{match_id}/leaderboard`
- `POST /api/matches/{match_id}/chat`
- `POST /api/matches/{match_id}/ask`
- `POST /api/matches/{match_id}/simulate` (admin)

## Development notes
This is an initial development starter, not production-hardened. Prediction scoring is not yet implemented, AI commentary/moderation uses a basic local fallback, and SQLite is intended for local development. For production, add PostgreSQL/Redis, robust delivery sequencing and reconnect handling, a real AI provider, HTTPS/WSS, and stronger security controls.
