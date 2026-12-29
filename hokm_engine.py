
import random
from copy import deepcopy


SUITS = ("hearts", "diamonds", "clubs", "spades")
RANKS = ("2", "3", "4", "5", "6", "7", "8",
         "9", "10", "J", "Q", "K", "A")

RANK_VALUE = {rank: value for value, rank in enumerate(RANKS, 2)}

TEAM_NAMES = {
    0: "Team 1",
    1: "Team 2"
}


class HokmError(Exception):
    """Invalid game action."""
    pass


class HokmGame:
    """
    Four-player Hokm engine.

    Seats:
        0 and 2 = Team 1
        1 and 3 = Team 2

    Each player receives five cards first.
    The hakim chooses trump.
    Then each player receives eight more cards.
    """

    def __init__(
        self,
        player_ids,
        hakim_seat=0,
        target_score=7,
        seed=None
    ):
        if len(player_ids) != 4:
            raise HokmError("Exactly four players are required.")

        if len(set(player_ids)) != 4:
            raise HokmError("Player IDs must be unique.")

        if hakim_seat not in range(4):
            raise HokmError("Invalid hakim seat.")

        if target_score < 1:
            raise HokmError("Invalid target score.")

        self.player_ids = list(player_ids)
        self.hakim_seat = hakim_seat
        self.target_score = target_score
        self.random = random.Random(seed)

        self.match_scores = [0, 0]
        self.hand_number = 1

        self._start_hand()

    @staticmethod
    def _make_deck():
        return [
            {"suit": suit, "rank": rank}
            for suit in SUITS
            for rank in RANKS
        ]

    @staticmethod
    def _card_id(card):
        return f'{card["rank"]}_{card["suit"]}'

    def _start_hand(self):
        self.deck = self._make_deck()
        self.random.shuffle(self.deck)

        self.hands = [[] for _ in range(4)]

        # Initial five cards for every player.
        for _ in range(5):
            for seat in range(4):
                self.hands[seat].append(self.deck.pop())

        self.trump_suit = None
        self.trick_cards = []
        self.tricks_won = [0, 0]

        self.current_turn = self.hakim_seat
        self.trick_number = 1

        self.status = "choosing_trump"
        self.hand_winner = None
        self.match_winner = None

    def _seat_of(self, player_id):
        try:
            return self.player_ids.index(player_id)
        except ValueError:
            raise HokmError("Player is not in this game.")

    @staticmethod
    def _team_of(seat):
        return seat % 2

    def choose_trump(self, player_id, suit):
        if self.status != "choosing_trump":
            raise HokmError("Trump selection is not available.")

        seat = self._seat_of(player_id)

        if seat != self.hakim_seat:
            raise HokmError("Only the hakim can choose trump.")

        if suit not in SUITS:
            raise HokmError("Invalid trump suit.")

        self.trump_suit = suit

        # Deal the remaining eight cards to each player.
        for _ in range(8):
            for player_seat in range(4):
                self.hands[player_seat].append(self.deck.pop())

        if self.deck:
            raise HokmError("Deck distribution error.")

        self.status = "playing"
        self.current_turn = self.hakim_seat

        return self.public_state()

    def _valid_cards(self, seat):
        hand = self.hands[seat]

        if not self.trick_cards:
            return list(hand)

        lead_suit = self.trick_cards[0]["card"]["suit"]

        matching = [
            card for card in hand
            if card["suit"] == lead_suit
        ]

        return matching if matching else list(hand)

    def legal_cards(self, player_id):
        seat = self._seat_of(player_id)

        if self.status != "playing":
            return []

        if seat != self.current_turn:
            return []

        return deepcopy(self._valid_cards(seat))

    def play_card(self, player_id, card_id):
        if self.status != "playing":
            raise HokmError("The hand is not currently playing.")

        seat = self._seat_of(player_id)

        if seat != self.current_turn:
            raise HokmError("It is not this player's turn.")

        hand = self.hands[seat]

        selected = next(
            (
                card for card in hand
                if self._card_id(card) == card_id
            ),
            None
        )

        if selected is None:
            raise HokmError("Card is not in player's hand.")

        legal = self._valid_cards(seat)

        if selected not in legal:
            raise HokmError("You must follow the leading suit.")

        hand.remove(selected)

        self.trick_cards.append({
            "seat": seat,
            "player_id": player_id,
            "card": deepcopy(selected)
        })

        if len(self.trick_cards) == 4:
            result = self._finish_trick()
            return result

        self.current_turn = (seat + 1) % 4

        return {
            "event": "card_played",
            "trick_complete": False,
            "next_turn": self.player_ids[self.current_turn]
        }

    def _card_strength(self, card, lead_suit):
        if card["suit"] == self.trump_suit:
            return (2, RANK_VALUE[card["rank"]])

        if card["suit"] == lead_suit:
            return (1, RANK_VALUE[card["rank"]])

        return (0, RANK_VALUE[card["rank"]])

    def _finish_trick(self):
        lead_suit = self.trick_cards[0]["card"]["suit"]

        winning_play = max(
            self.trick_cards,
            key=lambda play: self._card_strength(
                play["card"], lead_suit
            )
        )

        winner_seat = winning_play["seat"]
        winning_team = self._team_of(winner_seat)

        self.tricks_won[winning_team] += 1

        completed_trick = deepcopy(self.trick_cards)

        self.trick_cards = []
        self.trick_number += 1
        self.current_turn = winner_seat

        hand_finished = sum(self.tricks_won) == 13

        if hand_finished:
            self._finish_hand()

        return {
            "event": "trick_complete",
            "trick": completed_trick,
            "winner": self.player_ids[winner_seat],
            "winning_seat": winner_seat,
            "winning_team": winning_team,
            "tricks_won": list(self.tricks_won),
            "hand_finished": hand_finished,
            "hand_winner": self.hand_winner,
            "match_winner": self.match_winner
        }

    def _finish_hand(self):
        if self.tricks_won[0] > self.tricks_won[1]:
            winner = 0
        else:
            winner = 1

        self.hand_winner = winner
        self.match_scores[winner] += 1
        self.status = "hand_finished"

        if self.match_scores[winner] >= self.target_score:
            self.status = "match_finished"
            self.match_winner = winner

    def start_next_hand(self, new_hakim_seat):
        if self.status != "hand_finished":
            raise HokmError("The current hand is not finished.")

        if new_hakim_seat not in range(4):
            raise HokmError("Invalid hakim seat.")

        if self.match_winner is not None:
            raise HokmError("The match is already finished.")

        self.hakim_seat = new_hakim_seat
        self.hand_number += 1
        self._start_hand()

        return self.public_state()

    def public_state(self):
        return {
            "status": self.status,
            "players": list(self.player_ids),
            "hakim": self.player_ids[self.hakim_seat],
            "hakim_seat": self.hakim_seat,
            "trump_suit": self.trump_suit,
            "current_turn": (
                self.player_ids[self.current_turn]
                if self.status == "playing"
                else None
            ),
            "trick_number": self.trick_number,
            "trick_cards": deepcopy(self.trick_cards),
            "tricks_won": list(self.tricks_won),
            "match_scores": list(self.match_scores),
            "hand_number": self.hand_number,
            "target_score": self.target_score,
            "hand_winner": self.hand_winner,
            "match_winner": self.match_winner
        }

    def player_view(self, player_id):
        seat = self._seat_of(player_id)

        state = self.public_state()

        # Only the requesting player receives their own cards.
        state["your_cards"] = deepcopy(self.hands[seat])
        state["your_seat"] = seat
        state["your_team"] = self._team_of(seat)

        if self.status == "choosing_trump":
            state["can_choose_trump"] = (
                seat == self.hakim_seat
            )
        else:
            state["can_choose_trump"] = False

        state["is_your_turn"] = (
            self.status == "playing"
            and seat == self.current_turn
        )

        return state
