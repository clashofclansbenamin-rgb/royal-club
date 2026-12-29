
import os
import secrets
import asyncio
from collections import defaultdict
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Header, HTTPException
from pydantic import BaseModel
from supabase import create_client
from auth import validate_telegram_init_data

app = FastAPI(title="Royal Club")

BOT_TOKEN = os.getenv("BOT_TOKEN")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

if not all([BOT_TOKEN, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY]):
    raise RuntimeError("Server environment variables are missing")

db = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

rooms = {}
quick_queue = []
lock = asyncio.Lock()


class RoomRequest(BaseModel):
    private: bool = False


def make_code():
    return str(secrets.randbelow(900000) + 100000)


async def get_player(init_data):
    user = validate_telegram_init_data(init_data or "")
    if not user:
        raise HTTPException(status_code=401, detail="Invalid Telegram login")

    player_id = int(user["id"])
    username = user.get("username")
    display_name = user.get("first_name", "Player")

    result = db.table("players").upsert({
        "telegram_id": player_id,
        "username": username,
        "display_name": display_name
    }, on_conflict="telegram_id").execute()

    return player_id


@app.get("/")
async def home():
    return {"name": "Royal Club", "status": "online"}


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/rooms")
async def create_room(
    request: RoomRequest,
    x_telegram_init_data: str = Header(default="")
):
    player_id = await get_player(x_telegram_init_data)

    async with lock:
        code = make_code()
        while code in rooms:
            code = make_code()

        rooms[code] = {
            "host": player_id,
            "private": request.private,
            "players": [player_id],
            "status": "waiting"
        }

    return {"room_code": code, "players": 1}


@app.post("/rooms/{code}/join")
async def join_room(
    code: str,
    x_telegram_init_data: str = Header(default="")
):
    player_id = await get_player(x_telegram_init_data)

    async with lock:
        room = rooms.get(code)

        if not room:
            raise HTTPException(404, "Room not found")

        if room["status"] != "waiting":
            raise HTTPException(409, "Game already started")

        if player_id in room["players"]:
            return {"joined": True, "players": len(room["players"])}

        if len(room["players"]) >= 4:
            raise HTTPException(409, "Room is full")

        room["players"].append(player_id)

    return {"joined": True, "players": len(room["players"])}


@app.post("/quick-match")
async def quick_match(
    x_telegram_init_data: str = Header(default="")
):
    player_id = await get_player(x_telegram_init_data)

    async with lock:
        if player_id in quick_queue:
            return {"status": "searching"}

        quick_queue.append(player_id)

        if len(quick_queue) >= 4:
            group = quick_queue[:4]
            del quick_queue[:4]

            code = make_code()
            while code in rooms:
                code = make_code()

            rooms[code] = {
                "host": group[0],
                "private": False,
                "players": group,
                "status": "waiting"
            }

            return {"status": "matched", "room_code": code}

    return {"status": "searching"}


@app.websocket("/ws/{code}")
async def room_socket(websocket: WebSocket, code: str):
    await websocket.accept()

    try:
        room = rooms.get(code)

        if not room:
            await websocket.send_json({"error": "Room not found"})
            await websocket.close()
            return

        await websocket.send_json({
            "event": "room_info",
            "players": len(room["players"]),
            "status": room["status"]
        })

        while True:
            message = await websocket.receive_json()

            # Game actions will be validated and handled by
            # the authoritative game engine in the next stage.
            await websocket.send_json({
                "event": "received",
                "message": "Action received"
            })

    except WebSocketDisconnect:
        pass
