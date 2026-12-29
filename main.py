
from copy import deepcopy

from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from auth import validate_telegram_init_data
from game_manager import game_manager, RoomError

app = FastAPI(title="Royal Club")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://stellular-sprinkles-beb037.netlify.app"
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)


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


async def get_player(init_data):
    user = validate_telegram_init_data(init_data or "")
    if not user:
        raise HTTPException(401, "ورود تلگرام معتبر نیست.")
    return int(user["id"])


def safe_room(info):
    info = deepcopy(info)
    info.pop("players", None)
    info.pop("host_id", None)
    return info


def safe_view(view):
    view = deepcopy(view)

    room = view.get("room", {})
    room.pop("players", None)
    room.pop("host_id", None)

    game = view.get("game")
    if not game:
        return view

    player_ids = game.get("players", [])

    game["players"] = [
        f"Player {i + 1}" for i in range(len(player_ids))
    ]

    current = game.pop("current_turn", None)
    game["current_turn_seat"] = (
        player_ids.index(current)
        if current in player_ids else None
    )

    hakim = game.pop("hakim", None)
    game["hakim_seat"] = (
        player_ids.index(hakim)
        if hakim in player_ids else None
    )

    for card in game.get("trick_cards", []):
        player_id = card.pop("player_id", None)
        card["seat"] = (
            player_ids.index(player_id)
            if player_id in player_ids else None
        )

    return view


def safe_result(result):
    result = deepcopy(result)
    result.pop("winner", None)

    for card in result.get("trick", []):
        card.pop("player_id", None)

    return result


async def notify_room(code, result=None):
    room = game_manager.rooms.get(code)
    if room is None:
        return

    for player_id, socket in list(room.connections.items()):
        try:
            view = await game_manager.get_view(code, player_id)

            payload = {
                "event": "state_update",
                "data": safe_view(view)
            }

            if result is not None:
                payload["result"] = safe_result(result)

            await socket.send_json(payload)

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
    player = await get_player(x_telegram_init_data)

    try:
        result = await game_manager.create_room(
            player, data.private
        )
        return safe_room(result)

    except RoomError as error:
        raise HTTPException(400, str(error))


@app.post("/rooms/join")
async def join_room(
    data: JoinRoom,
    x_telegram_init_data: str = Header(default="")
):
    player = await get_player(x_telegram_init_data)

    try:
        result = await game_manager.join_room(
            data.room_code, player
        )
        await notify_room(data.room_code)
        return safe_room(result)

    except RoomError as error:
        raise HTTPException(400, str(error))


@app.post("/quick-match")
async def quick_match(
    x_telegram_init_data: str = Header(default="")
):
    player = await get_player(x_telegram_init_data)
    result = await game_manager.quick_match(player)
    result.pop("players", None)
    return result


@app.get("/rooms/{code}")
async def room_state(
    code: str,
    x_telegram_init_data: str = Header(default="")
):
    player = await get_player(x_telegram_init_data)

    try:
        result = await game_manager.get_view(code, player)
        return safe_view(result)

    except RoomError as error:
        raise HTTPException(400, str(error))


@app.post("/rooms/{code}/start")
async def start_game(
    code: str,
    x_telegram_init_data: str = Header(default="")
):
    player = await get_player(x_telegram_init_data)

    try:
        result = await game_manager.start_game(code, player)
        await notify_room(code)
        return safe_view(result)

    except RoomError as error:
        raise HTTPException(400, str(error))


@app.post("/rooms/{code}/trump")
async def choose_trump(
    code: str,
    data: TrumpChoice,
    x_telegram_init_data: str = Header(default="")
):
    player = await get_player(x_telegram_init_data)

    try:
        result = await game_manager.choose_trump(
            code, player, data.suit
        )
        await notify_room(code)
        return safe_view(result)

    except RoomError as error:
        raise HTTPException(400, str(error))


@app.post("/rooms/{code}/play")
async def play_card(
    code: str,
    data: CardMove,
    x_telegram_init_data: str = Header(default="")
):
    player = await get_player(x_telegram_init_data)

    try:
        result = await game_manager.play_card(
            code, player, data.card_id
        )

        await notify_room(code, result.get("result"))

        result["result"] = safe_result(result["result"])
        result["view"] = safe_view(result["view"])

        return result

    except RoomError as error:
        raise HTTPException(400, str(error))


@app.post("/rooms/{code}/next-hand")
async def next_hand(
    code: str,
    data: NextHand,
    x_telegram_init_data: str = Header(default="")
):
    player = await get_player(x_telegram_init_data)

    try:
        result = await game_manager.next_hand(
            code, player, data.hakim_seat
        )
        await notify_room(code)
        return safe_view(result)

    except RoomError as error:
        raise HTTPException(400, str(error))


@app.websocket("/ws/{code}")
async def room_socket(websocket: WebSocket, code: str):
    init_data = websocket.query_params.get("init_data", "")
    user = validate_telegram_init_data(init_data)

    if not user:
        await websocket.close(code=1008)
        return

    player = int(user["id"])
    room = game_manager.rooms.get(code)

    if room is None or player not in room.players:
        await websocket.close(code=1008)
        return

    await websocket.accept()

    try:
        await game_manager.attach_connection(
            code, player, websocket
        )

        view = await game_manager.get_view(code, player)

        await websocket.send_json({
            "event": "connected",
            "data": safe_view(view)
        })

        await notify_room(code)

        while True:
            message = await websocket.receive_json()

            if message.get("action") == "refresh":
                view = await game_manager.get_view(code, player)

                await websocket.send_json({
                    "event": "state_update",
                    "data": safe_view(view)
                })

            elif message.get("action") == "ping":
                await websocket.send_json({
                    "event": "pong"
                })

    except (WebSocketDisconnect, RuntimeError):
        pass

    finally:
        await game_manager.disconnect(code, player)
        await notify_room(code)
