
import os
import random
import asyncio
import secrets
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

app = FastAPI(title="Royal Club")

rooms = {}
rooms_lock = asyncio.Lock()

SUITS = ["hearts", "diamonds", "clubs", "spades"]
RANKS = ["2", "3", "4", "5", "6", "7", "8",
         "9", "10", "J", "Q", "K", "A"]

VALUE = {r: i for i, r in enumerate(RANKS)}


class Game:
    def __init__(self):
        deck = [
            {"suit": s, "rank": r}
            for s in SUITS for r in RANKS
        ]
        random.shuffle(deck)

        self.hands = [
            deck[i * 13:(i + 1) * 13]
            for i in range(4)
        ]

        self.trump = None
        self.hakem = 0
        self.turn = 0
        self.trick = []
        self.scores = [0, 0]
        self.trick_number = 0
        self.finished = False

    def choose_trump(self, player, suit):
        if player != self.hakem:
            return False
        if self.trump is not None or suit not in SUITS:
            return False
        self.trump = suit
        return True

    def play(self, player, index):
        if self.finished or self.trump is None:
            return False, "بازی آماده نیست"

        if player != self.turn:
            return False, "نوبت شما نیست"

        if type(index) is not int:
            return False, "شماره کارت نامعتبر است"

        hand = self.hands[player]

        if not 0 <= index < len(hand):
            return False, "کارت نامعتبر است"

        card = hand[index]

        if self.trick:
            lead = self.trick[0]["card"]["suit"]

            if any(c["suit"] == lead for c in hand):
                if card["suit"] != lead:
                    return False, "باید از خال شروع‌شده بازی کنید"

        hand.pop(index)

        self.trick.append({
            "player": player,
            "card": card
        })

        if len(self.trick) < 4:
            self.turn = (self.turn + 1) % 4
            return True, "کارت ثبت شد"

        lead = self.trick[0]["card"]["suit"]

        def power(item):
            card = item["card"]
            if card["suit"] == self.trump:
                return (2, VALUE[card["rank"]])
            if card["suit"] == lead:
                return (1, VALUE[card["rank"]])
            return (0, VALUE[card["rank"]])

        winner = max(self.trick, key=power)["player"]

        self.scores[winner % 2] += 1
        self.trick_number += 1
        self.trick = []
        self.turn = winner

        if self.trick_number == 13:
            self.finished = True

        return True, {
            "winner": winner,
            "scores": self.scores,
            "finished": self.finished
        }

    def view(self, player):
        return {
            "your_seat": player,
            "your_cards": self.hands[player],
            "trump": self.trump,
            "hakem": self.hakem,
            "turn": self.turn,
            "trick": self.trick,
            "scores": self.scores,
            "trick_number": self.trick_number,
            "finished": self.finished
        }


def new_room():
    code = secrets.token_hex(3).upper()
    return {
        "players": {},
        "game": None
    }, code


@app.get("/")
async def home():
    return {"status": "online", "game": "Royal Club"}


@app.get("/health")
async def health():
    return {"ok": True}


@app.post("/rooms")
async def create_room():
    async with rooms_lock:
        while True:
            room, code = new_room()
            if code not in rooms:
                rooms[code] = room
                return {"room_code": code}


@app.websocket("/ws/{room_code}")
async def connect(websocket: WebSocket, room_code: str):
    await websocket.accept()

    async with rooms_lock:
        room = rooms.get(room_code)

        if room is None:
            await websocket.send_json({"error": "اتاق پیدا نشد"})
            await websocket.close()
            return

        if len(room["players"]) >= 4:
            await websocket.send_json({"error": "اتاق پر است"})
            await websocket.close()
            return

        seat = next(
            i for i in range(4)
            if i not in room["players"]
        )

        room["players"][seat] = websocket

        if len(room["players"]) == 4:
            room["game"] = Game()

    try:
        while True:
            data = await websocket.receive_json()
            game = room["game"]

            if game is None:
                await websocket.send_json({
                    "error": "منتظر چهار بازیکن هستیم"
                })
                continue

            action = data.get("action")

            if action == "choose_trump":
                success = game.choose_trump(
                    seat, data.get("suit")
                )
                result = {"success": success}

            elif action == "play_card":
                success, message = game.play(
                    seat, data.get("card_index")
                )
                result = {
                    "success": success,
                    "message": message
                }

            else:
                result = {"error": "دستور ناشناخته"}

            for player_id, connection in list(
                room["players"].items()
            ):
                try:
                    await connection.send_json({
                        "event": "game_update",
                        "result": result,
                        "state": game.view(player_id)
                    })
                except Exception:
                    pass

    except WebSocketDisconnect:
        async with rooms_lock:
            room["players"].pop(seat, None)
