import asyncio, random
from collections import defaultdict
from sqlalchemy import select, func
from .database import SessionLocal
from .models import Ball, Prediction

clients = defaultdict(set)
simulator_task = None
NAMES = ["A. Sharma", "V. Kumar", "R. Patel", "S. Iyer"]
BOWLERS = ["M. Starc", "J. Bumrah", "P. Singh", "A. Khan"]


def ball_dict(b):
    return {"type": "ball", "seq": b.seq, "matchId": b.match_id, "innings": b.innings,
            "over": b.over, "ball": b.ball_in_over, "batter": b.batter, "bowler": b.bowler,
            "runs": b.runs, "extras": b.extras, "total": b.total, "wicket": b.wicket,
            "legal": b.legal, "commentary": b.commentary}


async def broadcast(match_id, payload):
    dead = []
    for ws in list(clients[match_id]):
        try:
            await ws.send_json(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        clients[match_id].discard(ws)


def make_commentary(data):
    if data["wicket"]:
        return f"WICKET! {data['bowler']} removes {data['batter']}."
    if data["total"] == 6:
        return f"SIX! {data['batter']} launches it for six."
    if data["total"] == 4:
        return f"FOUR! Excellent timing from {data['batter']}."
    if data["total"] == 0:
        return f"Dot ball from {data['bowler']}."
    return f"{data['batter']} collects {data['total']} run(s)."


def create_delivery(match_id="demo"):
    db = SessionLocal()
    try:
        last = db.scalar(select(func.max(Ball.seq)).where(Ball.match_id == match_id)) or 0
        previous = db.scalar(select(Ball).where(Ball.match_id == match_id).order_by(Ball.seq.desc()).limit(1))
        innings = previous.innings if previous else 1
        over = previous.over if previous else 0
        ball_no = previous.ball_in_over if previous else 0
        if previous and previous.legal and previous.ball_in_over >= 6:
            over += 1
            ball_no = 0
        legal = random.random() > 0.04
        runs = random.choices([0, 1, 2, 3, 4, 6], weights=[30, 35, 12, 3, 15, 5])[0]
        wicket = random.random() < 0.035
        extras = 1 if not legal else 0
        total = runs + extras
        if legal:
            ball_no += 1
        if over >= 20:
            innings = 2 if innings == 1 else 1
            over, ball_no = 0, 1 if legal else 0
        payload = {"type": "ball", "seq": last + 1, "matchId": match_id, "innings": innings,
                   "over": over, "ball": ball_no, "batter": random.choice(NAMES),
                   "bowler": random.choice(BOWLERS), "runs": runs, "extras": extras,
                   "total": total, "wicket": wicket, "legal": legal, "commentary": ""}
        payload["commentary"] = make_commentary(payload)
        row = Ball(match_id=match_id, seq=payload["seq"], innings=innings, over=over,
                   ball_in_over=ball_no, batter=payload["batter"], bowler=payload["bowler"],
                   runs=runs, extras=extras, total=total, wicket=wicket, legal=legal,
                   commentary=payload["commentary"])
        db.add(row)
        db.commit()
        if legal and ball_no == 6:
            over_runs = db.scalar(select(func.sum(Ball.total)).where(
                Ball.match_id == match_id, Ball.innings == innings, Ball.over == over
            )) or 0
            bucket = "0-5" if over_runs <= 5 else "6-10" if over_runs <= 10 else "11+"
            predictions = db.scalars(select(Prediction).where(
                Prediction.match_id == match_id, Prediction.innings == innings,
                Prediction.over == over, Prediction.points == 0
            )).all()
            for prediction in predictions:
                prediction.points = 10 if prediction.bucket == bucket else 0
            if predictions:
                db.commit()
        return payload
    finally:
        db.close()


async def simulator():
    while True:
        try:
            payload = await asyncio.to_thread(create_delivery, "demo")
            await broadcast("demo", payload)
        except Exception as exc:
            print("Simulator error:", exc)
        await asyncio.sleep(2.5)


async def replay_then_join(ws, match_id, since):
    db = SessionLocal()
    try:
        rows = db.scalars(select(Ball).where(Ball.match_id == match_id, Ball.seq > since).order_by(Ball.seq)).all()
        for row in rows:
            await ws.send_json(ball_dict(row))
    finally:
        db.close()
    clients[match_id].add(ws)
