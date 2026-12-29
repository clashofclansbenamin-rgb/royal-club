
import os
import asyncio
from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from auth import validate_telegram_init_data
from game_manager import game_manager, RoomError

app = FastAPI(title="Royal Club")


class CreateRoom(BaseModel):
    private: bool = False


class JoinRoom(BaseModel):
    room_code: str


class TrumpChoice(BaseModel):
    suit: str


class CardMove(BaseModel):
    card_id: str


class NextHand(BaseModel):
    hakim_seat: int


async def authenticated_player(init_data):
    user = validate_telegram_init_data(init_data or "")
    if not user:
        raise HTTPException(401, "Telegram authentication failed")
    return int(user["id"])


def handle_error(error):
    raise HTTPException(400, str(error))


async def notify_room(code):
    room = game_manager.rooms.get(code)
    if room is None:
        return

    for player_id, socket in list(room.connections.items()):
        try:
            view = game_manager.get_player_view(room, player_id)
            await socket.send_json({
                "event": "state_update",
                "data": view
            })
        except Exception:
            room.connections.pop(player_id, None)


@app.get("/")
async def home():
    return {"name": "Royal Club", "status": "online"}


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/rooms")
async def create_room(
    data: CreateRoom,
    x_telegram_init_data: str = Header(default="")
):
    player = await authenticated_player(x_telegram_init_data)
    try:
        return await game_manager.create_room(player, data.private)
    except RoomError as error:
        handle_error(error)


@app.post("/rooms/join")
async def join_room(
    data: JoinRoom,
    x_telegram_init_data: str = Header(default="")
):
    player = await authenticated_player(x_telegram_init_data)
    try:
        return await game_manager.join_room(data.room_code, player)
    except RoomError as error:
        handle_error(error)


@app.post("/quick-match")
async def quick_match(
    x_telegram_init_data: str = Header(default="")
):
    player = await authenticated_player(x_telegram_init_data)
    try:
        return await game_manager.quick_match(player)
    except RoomError as error:
        handle_error(error)


@app.get("/rooms/{code}")
async def room_state(
    code: str,
    x_telegram_init_data: str = Header(default="")
):
    player = await authenticated_player(x_telegram_init_data)
    try:
        return await game_manager.get_view(code, player)
    except RoomError as error:
        handle_error(error)


@app.post("/rooms/{code}/start")
async def start_game(
    code: str,
    x_telegram_init_data: str = Header(default="")
):
    player = await authenticated_player(x_telegram_init_data)
    try:
        result = await game_manager.start_game(code, player)
        await notify_room(code)
        return result
    except RoomError as error:
        handle_error(error)


@app.post("/rooms/{code}/trump")
async def choose_trump(
    code: str,
    data: TrumpChoice,
    x_telegram_init_data: str = Header(default="")
):
    player = await authenticated_player(x_telegram_init_data)
    try:
        result = await game_manager.choose_trump(
            code, player, data.suit
        )
        await notify_room(code)
        return result
    except RoomError as error:
        handle_error(error)


@app.post("/rooms/{code}/play")
async def play_card(
    code: str,
    data: CardMove,
    x_telegram_init_data: str = Header(default="")
):
    player = await authenticated_player(x_telegram_init_data)
    try:
        result = await game_manager.play_card(
            code, player, data.card_id
        )
        await notify_room(code)
        return result
    except RoomError as error:
        handle_error(error)


@app.post("/rooms/{code}/next-hand")
async def next_hand(
    code: str,
    data: NextHand,
    x_telegram_init_data: str = Header(default="")
):
    player = await authenticated_player(x_telegram_init_data)
    try:
        result = await game_manager.next_hand(
            code, player, data.hakim_seat
        )
        await notify_room(code)
        return result
    except RoomError as error:
        handle_error(error)


@app.websocket("/ws/{code}")
async def room_socket(websocket: WebSocket, code: str):
    init_data = websocket.query_params.get("init_data", "")
    user = validate_telegram_init_data(init_data)

    if not user:
        await websocket.close(code=1008)
        return

    player = int(user["id"])

    try:
        room = game_manager.rooms.get(code)
        if room is None or player not in room.players:
            await websocket.close(code=1008)
            return

        await websocket.accept()
        await game_manager.attach_connection(code, player, websocket)

        view = await game_manager.get_view(code, player)
        await websocket.send_json({
            "event": "connected",
            "data": view
        })

        await notify_room(code)

        while True:
            message = await websocket.receive_json()

            if message.get("action") == "refresh":
                view = await game_manager.get_view(code, player)
                await websocket.send_json({
                    "event": "state_update",
                    "data": view
                })

            elif message.get("action") == "ping":
                await websocket.send_json({"event": "pong"})

    except (WebSocketDisconnect, RuntimeError):
        await game_manager.disconnect(code, player)
        await notify_room(code)

    except RoomError:
        await websocket.close(code=1008)


