
import asyncio
import secrets
from dataclasses import dataclass, field
from typing import Optional

from hokm_engine import HokmGame, HokmError


class RoomError(Exception):
    pass


@dataclass
class Room:
    code: str
    host_id: int
    private: bool = False
    players: list = field(default_factory=list)
    connections: dict = field(default_factory=dict)
    game: Optional[HokmGame] = None
    status: str = "waiting"
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class GameManager:
    def __init__(self):
        self.rooms = {}
        self.quick_queue = []
        self.lock = asyncio.Lock()

    @staticmethod
    def _new_code():
        return str(secrets.randbelow(900000) + 100000)

    async def create_room(self, player_id, private=False):
        async with self.lock:
            code = self._new_code()
            while code in self.rooms:
                code = self._new_code()

            room = Room(
                code=code,
                host_id=player_id,
                private=private,
                players=[player_id]
            )
            self.rooms[code] = room
            return self.room_info(room)

    async def join_room(self, code, player_id):
        async with self.lock:
            room = self.rooms.get(code)
            if room is None:
                raise RoomError("اتاق پیدا نشد.")

            async with room.lock:
                if room.status != "waiting":
                    raise RoomError("بازی شروع شده است.")
                if player_id in room.players:
                    return self.room_info(room)
                if len(room.players) >= 4:
                    raise RoomError("اتاق پر است.")

                room.players.append(player_id)
                return self.room_info(room)

    async def quick_match(self, player_id):
        async with self.lock:
            for room in self.rooms.values():
                if (
                    room.status == "waiting"
                    and not room.private
                    and player_id in room.players
                ):
                    return {
                        "status": "matched",
                        "room_code": room.code
                    }

            if player_id in self.quick_queue:
                return {"status": "searching"}

            self.quick_queue.append(player_id)

            if len(self.quick_queue) < 4:
                return {"status": "searching"}

            group = self.quick_queue[:4]
            del self.quick_queue[:4]

            code = self._new_code()
            while code in self.rooms:
                code = self._new_code()

            room = Room(
                code=code,
                host_id=group[0],
                private=False,
                players=group
            )
            self.rooms[code] = room

            return {
                "status": "matched",
                "room_code": code
            }

    async def start_game(self, code, player_id):
        room = self._get_room(code)

        async with room.lock:
            if player_id != room.host_id:
                raise RoomError("فقط سازنده اتاق می‌تواند بازی را شروع کند.")
            if room.status != "waiting":
                raise RoomError("اتاق در وضعیت انتظار نیست.")
            if len(room.players) != 4:
                raise RoomError("برای شروع به چهار بازیکن نیاز است.")

            room.game = HokmGame(
                player_ids=room.players,
                hakim_seat=0
            )
            room.status = "choosing_trump"

            return self.get_player_view(room, player_id)

    async def choose_trump(self, code, player_id, suit):
        room = self._get_room(code)

        async with room.lock:
            if room.game is None:
                raise RoomError("بازی هنوز شروع نشده است.")

            try:
                room.game.choose_trump(player_id, suit)
            except HokmError as exc:
                raise RoomError(str(exc)) from exc

            room.status = "playing"
            return self.get_player_view(room, player_id)

    async def play_card(self, code, player_id, card_id):
        room = self._get_room(code)

        async with room.lock:
            if room.game is None:
                raise RoomError("بازی هنوز شروع نشده است.")

            try:
                result = room.game.play_card(player_id, card_id)
            except HokmError as exc:
                raise RoomError(str(exc)) from exc

            room.status = room.game.status

            return {
                "result": result,
                "view": self.get_player_view(room, player_id)
            }

    async def next_hand(self, code, player_id, hakim_seat):
        room = self._get_room(code)

        async with room.lock:
            if player_id != room.host_id:
                raise RoomError("فقط سازنده اتاق می‌تواند دور بعد را شروع کند.")
            if room.game is None:
                raise RoomError("بازی هنوز شروع نشده است.")

            try:
                room.game.start_next_hand(hakim_seat)
            except HokmError as exc:
                raise RoomError(str(exc)) from exc

            room.status = "choosing_trump"
            return self.get_player_view(room, player_id)

    async def get_view(self, code, player_id):
        room = self._get_room(code)

        async with room.lock:
            return self.get_player_view(room, player_id)

    @staticmethod
    def get_player_view(room, player_id):
        if player_id not in room.players:
            raise RoomError("شما عضو این اتاق نیستید.")

        result = {
            "room": GameManager.room_info(room),
            "your_seat": room.players.index(player_id)
        }

        if room.game is not None:
            result["game"] = room.game.player_view(player_id)

        return result

    def _get_room(self, code):
        room = self.rooms.get(code)
        if room is None:
            raise RoomError("اتاق پیدا نشد.")
        return room

    @staticmethod
    def room_info(room):
        return {
            "room_code": room.code,
            "host_id": room.host_id,
            "private": room.private,
            "players": list(room.players),
            "player_count": len(room.players),
            "status": room.status
        }

    async def leave_room(self, code, player_id):
        room = self._get_room(code)

        async with room.lock:
            if room.status != "waiting":
                raise RoomError("در زمان بازی نمی‌توان اتاق را ترک کرد.")
            if player_id not in room.players:
                return False

            room.players.remove(player_id)

            if not room.players:
                self.rooms.pop(code, None)
                return True

            if room.host_id == player_id:
                room.host_id = room.players[0]

            return True

    async def attach_connection(self, code, player_id, websocket):
        room = self._get_room(code)

        async with room.lock:
            if player_id not in room.players:
                raise RoomError("شما عضو این اتاق نیستید.")
            room.connections[player_id] = websocket
            return True

    async def disconnect(self, code, player_id):
        room = self.rooms.get(code)
        if room is None:
            return False

        async with room.lock:
            room.connections.pop(player_id, None)
            return True


game_manager = GameManager()
