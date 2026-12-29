
import random

SUITS = ["دل", "خشت", "گشنیز", "پیک"]
RANKS = ["۲", "۳", "۴", "۵", "۶", "۷", "۸", "۹", "۱۰", "سرباز", "بی‌بی", "شاه", "آس"]


class HokmError(Exception):
    pass


class HokmGame:
    def __init__(self, player_ids, hakim_seat=0):
        if len(player_ids) != 4 or len(set(player_ids)) != 4:
            raise HokmError("بازی به چهار بازیکن نیاز دارد.")
        if hakim_seat not in range(4):
            raise HokmError("جایگاه حاکم معتبر نیست.")

        self.players = list(player_ids)
        self.hakem_seat = hakim_seat
        self.hakem = self.players[hakim_seat]
        self.hands = {p: [] for p in self.players}
        self.trump = None
        self.table = []
        self.trick_cards = []
        self.tricks = [0, 0]
        self.scores = [0, 0]
        self.phase = "choosing_trump"
        self.status = "choosing_trump"
        self.current_turn = self.hakem
        self._deal()

    def _deal(self):
        deck = [
            {"id": f"{suit}-{rank}", "suit": suit, "rank": rank}
            for suit in SUITS for rank in RANKS
        ]
        random.shuffle(deck)
        self.deck = deck

        for _ in range(5):
            self.hands[self.hakem].append(self.deck.pop())

    def choose_trump(self, player_id, suit):
        if self.phase != "choosing_trump":
            raise HokmError("زمان انتخاب حکم نیست.")
        if player_id != self.hakem:
            raise HokmError("فقط حاکم حکم را انتخاب می‌کند.")
        if suit not in SUITS:
            raise HokmError("خال معتبر نیست.")

        self.trump = suit

        for player in self.players:
            target = 13
            while len(self.hands[player]) < target:
                self.hands[player].append(self.deck.pop())

        self.phase = "playing"
        self.status = "playing"
        self.current_turn = self.hakem
        return self.public_state()

    @staticmethod
    def _rank(card):
        return RANKS.index(card["rank"])

    def play_card(self, player_id, card_id):
        if self.phase != "playing":
            raise HokmError("بازی در حال اجرا نیست.")
        if player_id != self.current_turn:
            raise HokmError("نوبت شما نیست.")

        hand = self.hands[player_id]
        index = next(
            (i for i, card in enumerate(hand)
             if card["id"] == card_id),
            None
        )
        if index is None:
            raise HokmError("این کارت در دست شما نیست.")

        card = hand[index]

        if self.table:
            led_suit = self.table[0]["card"]["suit"]
            if any(c["suit"] == led_suit for c in hand):
                if card["suit"] != led_suit:
                    raise HokmError("باید از خال شروع‌شده پیروی کنید.")

        hand.pop(index)
        self.table.append({"player_id": player_id, "card": card})
        self.trick_cards = self.table

        if len(self.table) < 4:
            seat = self.players.index(player_id)
            self.current_turn = self.players[(seat + 1) % 4]
            return {"status": "card_played", "winner": None}

        led_suit = self.table[0]["card"]["suit"]

        def strength(item):
            c = item["card"]
            if c["suit"] == self.trump:
                return (2, self._rank(c))
            if c["suit"] == led_suit:
                return (1, self._rank(c))
            return (0, self._rank(c))

        winner_item = max(self.table, key=strength)
        winner = winner_item["player_id"]
        team = self.players.index(winner) % 2
        self.tricks[team] += 1

        completed_trick = list(self.table)
        self.table = []
        self.trick_cards = []
        self.current_turn = winner

        finished = self.tricks[0] >= 7 or self.tricks[1] >= 7
        if finished:
            winning_team = 0 if self.tricks[0] >= 7 else 1
            self.scores[winning_team] += 1
            self.phase = "hand_finished"
            self.status = "hand_finished"

        return {
            "status": "trick_finished",
            "winner": winner,
            "trick": completed_trick,
            "tricks": self.tricks[:],
            "scores": self.scores[:],
            "game_finished": finished
        }

    def start_next_hand(self, hakim_seat):
        if self.phase != "hand_finished":
            raise HokmError("دور فعلی هنوز تمام نشده است.")
        if hakim_seat not in range(4):
            raise HokmError("جایگاه حاکم معتبر نیست.")

        self.hakem_seat = hakim_seat
        self.hakem = self.players[hakim_seat]
        self.hands = {p: [] for p in self.players}
        self.trump = None
        self.table = []
        self.trick_cards = []
        self.tricks = [0, 0]
        self.phase = "choosing_trump"
        self.status = "choosing_trump"
        self.current_turn = self.hakem
        self._deal()

    def player_view(self, player_id):
        if player_id not in self.players:
            raise HokmError("بازیکن در این بازی نیست.")

        return {
            "phase": self.phase,
            "status": self.status,
            "players": self.players[:],
            "your_cards": self.hands[player_id][:],
            "trump": self.trump,
            "hakem": self.hakem,
            "current_turn": self.current_turn,
            "trick_cards": self.table[:],
            "tricks": self.tricks[:],
            "scores": self.scores[:]
        }

    def public_state(self):
        return {
            "phase": self.phase,
            "status": self.status,
            "players": self.players[:],
            "hakem": self.hakem,
            "trump": self.trump,
            "current_turn": self.current_turn,
            "tricks": self.tricks[:],
            "scores": self.scores[:]
        }
