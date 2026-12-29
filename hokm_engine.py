
import random

SUITS = ["دل", "خشت", "گشنیز", "پیک"]
RANKS = ["۲", "۳", "۴", "۵", "۶", "۷", "۸", "۹", "۱۰", "سرباز", "بی‌بی", "شاه", "آس"]


class HokmGame:
    def __init__(self, players):
        if len(players) != 4 or len(set(players)) != 4:
            raise ValueError("بازی به چهار بازیکن متفاوت نیاز دارد.")

        self.players = list(players)
        self.deck = [
            {"suit": suit, "rank": rank}
            for suit in SUITS
            for rank in RANKS
        ]
        random.shuffle(self.deck)

        self.hands = {player: [] for player in players}
        self.hakem = players[0]
        self.hakem_index = 0
        self.trump = None
        self.phase = "initial_deal"
        self.current_turn = self.hakem
        self.table = []
        self.tricks = [0, 0]
        self.scores = [0, 0]
        self.hand_number = 1

        # پنج کارت اول فقط به حاکم داده می‌شود.
        for _ in range(5):
            self.hands[self.hakem].append(self.deck.pop())

        self.phase = "choose_trump"

    def choose_trump(self, player, suit):
        if self.phase != "choose_trump":
            raise ValueError("اکنون زمان انتخاب حکم نیست.")
        if player != self.hakem:
            raise ValueError("فقط حاکم می‌تواند حکم انتخاب کند.")
        if suit not in SUITS:
            raise ValueError("خال انتخابی معتبر نیست.")

        self.trump = suit

        # ۸ کارت باقی‌مانده به هر بازیکن داده می‌شود.
        for other in self.players:
            needed = 8 if other == self.hakem else 13
            while len(self.hands[other]) < needed:
                self.hands[other].append(self.deck.pop())

        self.phase = "playing"
        self.current_turn = self.hakem
        return self.public_state()

    def card_value(self, card):
        return RANKS.index(card["rank"])

    def play_card(self, player, card_index):
        if self.phase != "playing":
            raise ValueError("بازی هنوز شروع نشده است.")
        if player != self.current_turn:
            raise ValueError("نوبت شما نیست.")

        hand = self.hands[player]

        if not isinstance(card_index, int) or not 0 <= card_index < len(hand):
            raise ValueError("انتخاب کارت معتبر نیست.")

        card = hand[card_index]

        if self.table:
            led_suit = self.table[0]["card"]["suit"]
            has_led_suit = any(c["suit"] == led_suit for c in hand)

            if has_led_suit and card["suit"] != led_suit:
                raise ValueError("باید از خال کارت اول بازی کنید.")

        hand.pop(card_index)
        self.table.append({"player": player, "card": card})

        if len(self.table) < 4:
            current_index = self.players.index(player)
            self.current_turn = self.players[(current_index + 1) % 4]
            return {"status": "card_played", "state": self.player_view(player)}

        winner = self._trick_winner()
        winning_team = self.players.index(winner) % 2
        self.tricks[winning_team] += 1
        self.table = []
        self.current_turn = winner

        if self.tricks[0] == 7 or self.tricks[1] == 7:
            self.scores[0] += self.tricks[0] == 7
            self.scores[1] += self.tricks[1] == 7
            self.phase = "hand_finished"

        return {
            "status": "trick_finished",
            "winner": winner,
            "tricks": self.tricks[:],
            "scores": self.scores[:],
            "game_finished": self.phase == "hand_finished"
        }

    def _trick_winner(self):
        led_suit = self.table[0]["card"]["suit"]

        def strength(item):
            card = item["card"]
            if card["suit"] == self.trump:
                return (2, self.card_value(card))
            if card["suit"] == led_suit:
                return (1, self.card_value(card))
            return (0, self.card_value(card))

        return max(self.table, key=strength)["player"]

    def player_view(self, player):
        return {
            "phase": self.phase,
            "your_cards": self.hands[player][:],
            "trump": self.trump,
            "your_turn": self.current_turn == player,
            "table": self.table[:],
            "tricks": self.tricks[:],
            "scores": self.scores[:]
        }

    def public_state(self):
        return {
            "phase": self.phase,
            "hakem": self.hakem,
            "trump": self.trump,
            "players": self.players[:],
            "current_turn": self.current_turn,
            "tricks": self.tricks[:],
            "scores": self.scores[:]
        }
