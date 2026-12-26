import asyncio
import re
import os
from dotenv import load_dotenv
load_dotenv()
from collections import defaultdict, deque
from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import select, func
from .database import Base, engine, get_db, SessionLocal
from .models import User, Ball, Prediction, ChatMessage
from .schemas import Signup, Login, PredictionIn, ChatIn, AskIn
from .auth import hash_password, verify_password, make_token, current_user, admin_user
from . import live, ai, highlightly

Base.metadata.create_all(bind=engine)
app = FastAPI(title="Krikbuzz Live API", version="0.2.0", description="Live cricket, predictions, fan chat and AI match assistant")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
chat_times = defaultdict(deque)


@app.on_event("startup")
async def startup():
    db = SessionLocal()
    try:
        if not db.scalar(select(User).where(User.email == "admin@krikbuzz.local")):
            db.add(User(email="admin@krikbuzz.local", name="Krikbuzz Admin",
                        password_hash=hash_password("Admin123!"), role="admin"))
            db.commit()
    finally:
        db.close()
    if live.simulator_task is None:
        live.simulator_task = asyncio.create_task(live.simulator())


@app.on_event("shutdown")
async def shutdown():
    if live.simulator_task:
        live.simulator_task.cancel()


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "krikbuzz-live", "ai_configured": bool(os.getenv("GEMINI_API_KEY")), "highlightly_configured": bool(os.getenv("HIGHLIGHTLY_API_KEY"))}


def user_json(user):
    return {"id": user.id, "email": user.email, "name": user.name, "role": user.role}


@app.post("/api/auth/signup")
def signup(data: Signup, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == data.email.lower())):
        raise HTTPException(409, "Email already registered")
    user = User(email=data.email.lower(), name=data.name.strip(), password_hash=hash_password(data.password), role="fan")
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"token": make_token(user), "user": user_json(user)}


@app.post("/api/auth/login")
def login(data: Login, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return {"token": make_token(user), "user": user_json(user)}


@app.get("/api/matches")
def matches(db: Session = Depends(get_db)):
    last = db.scalar(select(Ball).where(Ball.match_id == "demo").order_by(Ball.seq.desc()).limit(1))
    return [{"id": "demo", "title": "India vs Australia", "format": "T20", "status": "LIVE", "seq": last.seq if last else 0}]


@app.get("/api/highlightly/matches")
def highlightly_matches(date: str | None = None, timezone: str = "Asia/Kolkata"):
    from datetime import date as date_type
    selected_date = date or date_type.today().isoformat()
    try:
        return highlightly.get_matches(selected_date, timezone)
    except highlightly.HighlightlyError as exc:
        raise HTTPException(exc.status_code, str(exc))


@app.get("/api/highlightly/matches/{match_id}")
def highlightly_match_detail(match_id: str):
    try:
        return highlightly.get_match(match_id)
    except highlightly.HighlightlyError as exc:
        raise HTTPException(exc.status_code, str(exc))

@app.get("/api/matches/{match_id}/balls")
def balls(match_id: str, since: int = 0, db: Session = Depends(get_db)):
    rows = db.scalars(select(Ball).where(Ball.match_id == match_id, Ball.seq > since).order_by(Ball.seq)).all()
    return {"balls": [live.ball_dict(b) for b in rows]}


@app.get("/api/matches/{match_id}/summary")
def match_summary(match_id: str, db: Session = Depends(get_db)):
    rows = db.scalars(select(Ball).where(Ball.match_id == match_id).order_by(Ball.seq)).all()
    if not rows:
        return {"matchId": match_id, "innings": 1, "runs": 0, "wickets": 0, "legalBalls": 0, "overs": "0.0", "runRate": 0.0}
    innings = rows[-1].innings
    current = [b for b in rows if b.innings == innings]
    runs = sum(b.total for b in current)
    wickets = sum(1 for b in current if b.wicket)
    legal = sum(1 for b in current if b.legal)
    return {"matchId": match_id, "innings": innings, "runs": runs, "wickets": wickets,
            "legalBalls": legal, "overs": f"{legal // 6}.{legal % 6}",
            "runRate": round(runs / (legal / 6), 2) if legal else 0.0}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket, matchId: str = "demo", since: int = 0):
    await ws.accept()
    try:
        await live.replay_then_join(ws, matchId, max(0, since))
        while True:
            try:
                await asyncio.wait_for(ws.receive_text(), timeout=25)
            except asyncio.TimeoutError:
                await ws.send_json({"type": "ping"})
    except WebSocketDisconnect:
        pass
    finally:
        live.clients[matchId].discard(ws)


@app.post("/api/matches/{match_id}/predictions")
def prediction(match_id: str, data: PredictionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if data.bucket not in ("0-5", "6-10", "11+"):
        raise HTTPException(422, "bucket must be 0-5, 6-10 or 11+")
    latest = db.scalar(select(Ball).where(Ball.match_id == match_id).order_by(Ball.seq.desc()).limit(1))
    innings = latest.innings if latest else 1
    current_over = latest.over if latest and latest.innings == data.innings else -1
    if data.innings != innings:
        raise HTTPException(409, "Predictions are only open for the current innings")
    if latest and latest.innings == data.innings and data.over <= current_over:
        raise HTTPException(409, "Predictions lock once the over has started")
    item = Prediction(user_id=user.id, match_id=match_id, innings=data.innings, over=data.over, bucket=data.bucket)
    db.add(item)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(409, "One prediction per fan per over")
    return {"status": "submitted", "prediction": {"innings": data.innings, "over": data.over, "bucket": data.bucket}}


@app.get("/api/matches/{match_id}/leaderboard")
def leaderboard(match_id: str, db: Session = Depends(get_db)):
    rows = db.execute(select(User.name, func.sum(Prediction.points).label("points"))
                      .join(Prediction, Prediction.user_id == User.id)
                      .where(Prediction.match_id == match_id).group_by(User.id)
                      .order_by(func.sum(Prediction.points).desc(), User.name)).all()
    return {"leaderboard": [{"name": r.name, "points": r.points or 0} for r in rows]}


@app.get("/api/matches/{match_id}/chat")
def chat_history(match_id: str, before: int | None = None, limit: int = 50, db: Session = Depends(get_db)):
    limit = min(max(limit, 1), 100)
    query = select(ChatMessage).where(ChatMessage.match_id == match_id)
    if before is not None:
        query = query.where(ChatMessage.id < before)
    rows = db.scalars(query.order_by(ChatMessage.id.desc()).limit(limit)).all()
    rows.reverse()
    return {"messages": [{"type": "chat", "id": m.id, "name": m.name, "text": m.text,
                          "createdAt": m.created_at.isoformat()} for m in rows]}


@app.post("/api/matches/{match_id}/chat")
async def chat(match_id: str, data: ChatIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    now = asyncio.get_running_loop().time()
    q = chat_times[user.id]
    while q and now - q[0] > 10:
        q.popleft()
    if len(q) >= 5:
        raise HTTPException(429, "Rate limit: maximum 5 messages per 10 seconds")
    text = data.text.strip()
    if re.search(r"\b(kill yourself|racial slur|hate you)\b", text, re.I):
        raise HTTPException(422, "Message blocked by moderation")
    moderation = await asyncio.to_thread(ai.moderate, text)
    if moderation is False:
        raise HTTPException(422, "Message blocked by AI chat moderation")
    q.append(now)
    item = ChatMessage(user_id=user.id, match_id=match_id, name=user.name, text=text)
    db.add(item)
    db.commit()
    db.refresh(item)
    payload = {"type": "chat", "id": item.id, "name": item.name, "text": item.text, "createdAt": item.created_at.isoformat()}
    await live.broadcast(match_id, payload)
    return payload


def match_context(match_id: str, db: Session):
    rows = db.scalars(select(Ball).where(Ball.match_id == match_id).order_by(Ball.seq)).all()
    if not rows:
        return "No deliveries have been recorded yet.", []
    innings = rows[-1].innings
    current = [b for b in rows if b.innings == innings]
    runs = sum(b.total for b in current)
    wickets = sum(1 for b in current if b.wicket)
    legal = sum(1 for b in current if b.legal)
    batters, bowlers = {}, {}
    for b in current:
        batters[b.batter] = batters.get(b.batter, 0) + b.runs
        bowlers[b.bowler] = bowlers.get(b.bowler, 0) + b.total
    top_batter = max(batters.items(), key=lambda x: x[1]) if batters else ("N/A", 0)
    top_bowler = min(bowlers.items(), key=lambda x: x[1]) if bowlers else ("N/A", 0)
    rate = runs / (legal / 6) if legal else 0
    context = (f"Match: India vs Australia, T20 demo. Current innings: {innings}. Score: {runs}/{wickets}. "
               f"Overs: {legal // 6}.{legal % 6}; run rate: {rate:.2f}. "
               f"Top batter by recorded batter runs: {top_batter[0]} ({top_batter[1]}). "
               f"Bowler with fewest conceded runs among recorded bowlers: {top_bowler[0]} ({top_bowler[1]}). "
               f"Recent deliveries: " + "; ".join(
                   f"{b.over}.{b.ball_in_over} {b.batter} {b.total} run(s){' wicket' if b.wicket else ''}" for b in current[-12:]))
    return context, rows


@app.post("/api/matches/{match_id}/ai/chat")
def ai_chat(match_id: str, data: AskIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    context, rows = match_context(match_id, db)
    answer = ai.answer_match(data.question, context)
    if not answer:
        q = data.question.lower()
        if not rows:
            answer = "The demo match is waiting for its first recorded delivery. Ask me again once the live feed has started."
        elif any(x in q for x in ["top scorer", "most runs", "highest scorer"]):
            current = [b for b in rows if b.innings == rows[-1].innings]
            scores = {}
            for b in current:
                scores[b.batter] = scores.get(b.batter, 0) + b.runs
            name, score = max(scores.items(), key=lambda x: x[1]) if scores else ("No batter", 0)
            answer = f"{name} is leading the recorded batter-runs list with {score} runs."
        elif "run rate" in q:
            current = [b for b in rows if b.innings == rows[-1].innings]
            legal = sum(1 for b in current if b.legal)
            total = sum(b.total for b in current)
            answer = f"The current run rate is {total / (legal / 6):.2f} runs per over." if legal else "No legal deliveries have been recorded yet."
        elif "wicket" in q:
            wickets = sum(1 for b in rows if b.innings == rows[-1].innings and b.wicket)
            answer = f"{wickets} wicket(s) have been recorded in this innings."
        else:
            answer = "I can answer questions about the current score, top scorer, run rate, wickets and recent deliveries. Configure GEMINI_API_KEY for broader AI-powered match chat."
    return {"answer": answer, "source": "gemini" if os.getenv("GEMINI_API_KEY") else "match-data-fallback"}


@app.post("/api/matches/{match_id}/ask")
def ask(match_id: str, data: AskIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ai_chat(match_id, data, user, db)


@app.get("/api/matches/{match_id}/recommendations")
def recommendations(match_id: str, db: Session = Depends(get_db)):
    context, rows = match_context(match_id, db)
    if not rows:
        return {"recommendations": ["Wait for the first few overs before making tactical decisions."], "source": "rules"}
    generated = ai.recommend(context)
    if generated:
        return {"recommendations": [line.strip(" -*•") for line in generated.splitlines() if line.strip()], "source": "gemini"}
    current = [b for b in rows if b.innings == rows[-1].innings]
    legal = sum(1 for b in current if b.legal)
    runs = sum(b.total for b in current)
    wickets = sum(1 for b in current if b.wicket)
    rate = runs / (legal / 6) if legal else 0
    tips = [
        "Batting: rotate strike regularly and target loose deliveries rather than forcing high-risk shots." if rate < 7 else "Batting: maintain the scoring tempo while protecting wickets.",
        "Bowling: vary pace and length, and build pressure with dot balls." if rate >= 8 else "Bowling: stay disciplined with line and length; avoid giving away extras.",
        "Match read: preserve wickets for the later overs." if wickets >= 3 else "Match read: the batting side has wickets available to accelerate later."
    ]
    return {"recommendations": tips, "source": "rules"}


@app.post("/api/matches/{match_id}/simulate")
async def simulate(match_id: str, user: User = Depends(admin_user)):
    payload = await asyncio.to_thread(live.create_delivery, match_id)
    await live.broadcast(match_id, payload)
    return payload
