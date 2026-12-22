import asyncio, re
from collections import defaultdict, deque
from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import select, func
from .database import Base, engine, get_db, SessionLocal
from .models import User, Ball, Prediction, ChatMessage
from .schemas import Signup, Login, PredictionIn, ChatIn, AskIn
from .auth import hash_password, verify_password, make_token, current_user, admin_user
from . import live

Base.metadata.create_all(bind=engine)
app = FastAPI(title="Krikbuzz Live API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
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
    return {"status":"ok"}

def user_json(user):
    return {"id":user.id,"email":user.email,"name":user.name,"role":user.role}

@app.post("/api/auth/signup")
def signup(data: Signup, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == data.email.lower())):
        raise HTTPException(409, "Email already registered")
    user = User(email=data.email.lower(), name=data.name, password_hash=hash_password(data.password), role="fan")
    db.add(user); db.commit(); db.refresh(user)
    return {"token":make_token(user),"user":user_json(user)}

@app.post("/api/auth/login")
def login(data: Login, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return {"token":make_token(user),"user":user_json(user)}

@app.get("/api/matches")
def matches(db: Session = Depends(get_db)):
    last = db.scalar(select(Ball).where(Ball.match_id=="demo").order_by(Ball.seq.desc()).limit(1))
    return [{"id":"demo","title":"India vs Australia","format":"T20","status":"LIVE",
             "seq":last.seq if last else 0}]

@app.get("/api/matches/{match_id}/balls")
def balls(match_id: str, since: int = 0, db: Session = Depends(get_db)):
    rows = db.scalars(select(Ball).where(Ball.match_id==match_id, Ball.seq>since).order_by(Ball.seq)).all()
    return {"balls":[live.ball_dict(b) for b in rows]}

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket, matchId: str = "demo", since: int = 0):
    await ws.accept()
    try:
        await live.replay_then_join(ws, matchId, max(0, since))
        while True:
            # Keep connection alive; client can send ping/last-seq messages.
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        live.clients[matchId].discard(ws)

@app.post("/api/matches/{match_id}/predictions")
def prediction(match_id: str, data: PredictionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if data.bucket not in ("0-5","6-10","11+"):
        raise HTTPException(422, "bucket must be 0-5, 6-10 or 11+")
    latest = db.scalar(select(Ball).where(Ball.match_id==match_id, Ball.innings==data.innings).order_by(Ball.seq.desc()).limit(1))
    current_over = latest.over if latest else 0
    if latest and latest.ball_in_over != 0 and data.over <= current_over:
        raise HTTPException(409, "Predictions lock when the over starts")
    if data.over < current_over:
        raise HTTPException(409, "That over has already started")
    item = Prediction(user_id=user.id, match_id=match_id, innings=data.innings, over=data.over, bucket=data.bucket)
    db.add(item)
    try: db.commit()
    except Exception:
        db.rollback(); raise HTTPException(409, "One prediction per fan per over")
    return {"status":"submitted","prediction":{"innings":data.innings,"over":data.over,"bucket":data.bucket}}

@app.get("/api/matches/{match_id}/leaderboard")
def leaderboard(match_id: str, db: Session = Depends(get_db)):
    rows = db.execute(select(User.name, func.sum(Prediction.points).label("points"))
                      .join(Prediction, Prediction.user_id==User.id)
                      .where(Prediction.match_id==match_id).group_by(User.id).order_by(func.sum(Prediction.points).desc())).all()
    return {"leaderboard":[{"name":r.name,"points":r.points or 0} for r in rows]}

@app.post("/api/matches/{match_id}/chat")
async def chat(match_id: str, data: ChatIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    now = asyncio.get_running_loop().time()
    q = chat_times[user.id]
    while q and now-q[0] > 10: q.popleft()
    if len(q) >= 5: raise HTTPException(429, "Rate limit: maximum 5 messages per 10 seconds")
    # Local safety baseline; replace/augment with a provider moderation API in production.
    if re.search(r"\b(kill yourself|racial slur|hate you)\b", data.text, re.I):
        raise HTTPException(422, "Message blocked by moderation")
    q.append(now)
    item = ChatMessage(user_id=user.id, match_id=match_id, name=user.name, text=data.text)
    db.add(item); db.commit(); db.refresh(item)
    payload = {"type":"chat","id":item.id,"name":item.name,"text":item.text}
    await live.broadcast(match_id, payload)
    return payload

@app.post("/api/matches/{match_id}/ask")
def ask(match_id: str, data: AskIn, db: Session = Depends(get_db)):
    rows = db.scalars(select(Ball).where(Ball.match_id==match_id).order_by(Ball.seq)).all()
    if not rows: return {"answer":"There is not enough match data yet to answer that."}
    q = data.question.lower()
    totals = {}
    for b in rows:
        if b.innings == rows[-1].innings:
            totals[b.batter] = totals.get(b.batter, 0) + b.runs
    if any(x in q for x in ["top scorer","most runs","highest scorer"]):
        name, score = max(totals.items(), key=lambda x:x[1])
        return {"answer":f"{name} is the top scorer in the current innings with {score} runs (based on recorded deliveries)."}
    if "run rate" in q:
        innings = rows[-1].innings
        legal_balls = sum(1 for b in rows if b.innings==innings and b.legal)
        runs = sum(b.total for b in rows if b.innings==innings)
        rr = runs / (legal_balls/6) if legal_balls else 0
        return {"answer":f"The current innings run rate is {rr:.2f} runs per over, based on {legal_balls} legal deliveries."}
    if "wicket" in q:
        wickets = sum(1 for b in rows if b.innings==rows[-1].innings and b.wicket)
        return {"answer":f"{wickets} wicket(s) are recorded in the current innings."}
    return {"answer":"I can't answer that reliably from the match data currently stored."}

@app.post("/api/matches/{match_id}/simulate")
async def simulate(match_id: str, user: User = Depends(admin_user)):
    payload = await asyncio.to_thread(live.create_delivery, match_id)
    await live.broadcast(match_id, payload)
    return payload
