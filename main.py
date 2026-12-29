
import os
import random
import asyncio
from collections import defaultdict

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

app = FastAPI(title="Royal Club")

rooms = {}

SUITS = ["hearts", "diamonds", "clubs", "spades"]
RANKS = ["2", "3", "4", "5", "6", "7", "8",
         "9", "10", "J", "Q", "K", "A"]

RANK_VALUE = {r: i for i, r in enumerate(RANKS)}


class HokmGame:
    def __init__(self):
        self.deck = [
            {"suit": s, "rank": r}
            for s in SUITS for r in RANKS
        ]
        random.shuffle(self.deck)

        self.hands = [
            self.deck[i * 13:(i + 1) * 13]
            for i in range(4)
        ]

        self.trump = None
        self.turn = 0
        self.leader = 0
        self.current_trick = []
        self.scores = [0, 0]
        self.trick_number = 0
        self.finished = False

    def choose_trump(self, player, suit):
        if player != 0:
            return False
        if suit not in SUITS or self.trump is not None:
            return False

        self.trump = suit
        return True

    def play_card(self, player, card_index):
        if self.finished or self.trump is None:
            return False, "Game is not ready"

        if player != self.turn:
            return False, "Not your turn"

        if not isinstance(card_index, int):
            return False, "Invalid card"

        if not 0 <= card_index < len(self.hands[player]):
            return False, "Invalid card"

        hand = self.hands[player]
        card = hand[card_index]

        if self.current_trick:
            lead_suit = self.current_trick[0]["card"]["suit"]

            has_lead = any(
                c["suit"] == lead_suit for c in hand
            )

            if has_lead and card["suit"] != lead_suit:
                return False, "You must follow the suit"

        hand.pop(card_index)

        self.current_trick.append({
            "player": player,
            "card": card
        })

        self.turn = (self.turn + 1) % 4

        if len(self.current_trick) == 4:
            winner = self.get_trick_winner()
            self.scores[winner % 2] += 1
            self.leader = winner
            self.turn = winner
            self.current_trick = []
            self.trick_number += 1

            if self.trick_number == 13:
                self.finished = True

            return True, {
                "trick_winner": winner,
                "scores": self.scores,
                "finished": self.finished
            }

        return True, {"next_turn": self.turn}

    def get_trick_winner(self):
        lead_suit = self.current_trick[0]["card"]["suit"]

        def card_power(item):
            card = item["card"]

            if card["suit"] == self.trump:
                return (2, RANK_VALUE[card["rank"]])

            if card["suit"] == lead_suit:
                return (1, RANK_VALUE[card["rank"]])

            return (0, RANK_VALUE[card["rank"]])

        return max(
            self.current_trick,
            key=card_power
        )["player"]


@app.get("/")
async def home():
    return {
        "status": "online",
        "game": "Royal Club Hokm"
    }


@app.get("/health")
async def health():
    return {"ok": True}


@app.websocket("/ws/{room_code}/{player_id}")
async def game_socket(
    websocket: WebSocket,
    room_code: str,
    player_id: int
):
    if player_id not in range(4):
        await websocket.close(code=1008)
        return

    await websocket.accept()

    room = rooms.setdefault(room_code, {
        "game": None,
        "connections": {}
    })

    room["connections"][player_id] = websocket

    if len(room["connections"]) == 4 and room["game"] is None:
        room["game"] = HokmGame()

    try:
        while True:
            data = await websocket.receive_json()
            game = room["game"]

            if game is None:
                await websocket.send_json({
                    "error": "Waiting for four players"
                })
                continue

            action = data.get("action")

            if action == "choose_trump":
                success = game.choose_trump(
                    player_id, data.get("suit")
                )
                result = {"success": success}

            elif action == "play_card":
                success, message = game.play_card(
                    player_id, data.get("card_index")
                )
                result = {
                    "success": success,
                    "result": message
                }

            else:
                result = {"error": "Unknown action"}

            await websocket.send_json(result)

    except WebSocketDisconnect:
        room["connections"].pop(player_id, None)
