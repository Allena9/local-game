"""Thread-safe game state for the Catch Phrase terminal game."""

from __future__ import annotations

import random
import threading
import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class Player:
    player_id: str
    name: str


class GameState:
    def __init__(self, words: list[str]) -> None:
        cleaned = [w.strip() for w in words if w.strip()]
        if not cleaned:
            raise ValueError("Word list is empty.")
        self._words = cleaned
        self._lock = threading.Lock()
        self._players: dict[str, Player] = {}
        self._turn_order: list[str] = []
        self._scores: dict[str, int] = {}
        self._status = "lobby"
        self._active_index: int | None = None
        self._current_word: str | None = None
        self._last_word: str | None = None

    def add_player(self, name: str) -> Player:
        with self._lock:
            player = Player(player_id=uuid.uuid4().hex[:8], name=name)
            self._players[player.player_id] = player
            self._turn_order.append(player.player_id)
            self._scores[player.player_id] = 0
            if self._active_index is None:
                self._active_index = 0
            return player

    def remove_player(self, player_id: str) -> tuple[str | None, bool]:
        with self._lock:
            player = self._players.pop(player_id, None)
            if player is None:
                return None, False

            was_active = self.current_active_player_id_unlocked() == player_id
            removed_index = self._turn_order.index(player_id)
            self._turn_order.remove(player_id)
            self._scores.pop(player_id, None)

            if not self._turn_order:
                self._status = "lobby"
                self._active_index = None
                self._current_word = None
                return player.name, was_active

            if self._active_index is None:
                self._active_index = 0
            elif removed_index < self._active_index:
                self._active_index -= 1
            elif removed_index == self._active_index:
                if self._active_index >= len(self._turn_order):
                    self._active_index = 0

            if self._status == "running" and was_active:
                self._current_word = self._draw_word_unlocked()

            return player.name, was_active

    def has_player(self, player_id: str | None) -> bool:
        if player_id is None:
            return False
        with self._lock:
            return player_id in self._players

    def start(self) -> tuple[bool, str]:
        with self._lock:
            if len(self._turn_order) < 1:
                return False, "At least one player is required."
            if self._status == "running":
                return False, "Game is already running."
            self._status = "running"
            if self._active_index is None or self._active_index >= len(self._turn_order):
                self._active_index = 0
            self._current_word = self._draw_word_unlocked()
            return True, "Game started."

    def apply_correct(self, player_id: str) -> tuple[bool, str]:
        with self._lock:
            if self._status != "running":
                return False, "Game is not running."
            if self.current_active_player_id_unlocked() != player_id:
                return False, "Only the active player can send 'correct'."
            self._scores[player_id] += 1
            self._advance_turn_unlocked()
            self._current_word = self._draw_word_unlocked()
            return True, "Point awarded. Turn advanced."

    def apply_pass(self, player_id: str) -> tuple[bool, str]:
        with self._lock:
            if self._status != "running":
                return False, "Game is not running."
            if self.current_active_player_id_unlocked() != player_id:
                return False, "Only the active player can send 'pass'."
            self._advance_turn_unlocked()
            self._current_word = self._draw_word_unlocked()
            return True, "Word passed. Turn advanced."

    def get_public_state(self) -> dict:
        with self._lock:
            active_id = self.current_active_player_id_unlocked()
            active_name = self._players[active_id].name if active_id else None
            scores_by_name = {
                self._players[player_id].name: score
                for player_id, score in self._scores.items()
                if player_id in self._players
            }
            return {
                "status": self._status,
                "active_player": active_name,
                "connected_count": len(self._players),
                "scores": scores_by_name,
            }

    def active_word_for_player(self, player_id: str | None) -> str | None:
        with self._lock:
            if self._status != "running":
                return None
            if player_id != self.current_active_player_id_unlocked():
                return None
            return self._current_word

    def current_active_player(self) -> Player | None:
        with self._lock:
            active_id = self.current_active_player_id_unlocked()
            if active_id is None:
                return None
            return self._players.get(active_id)

    def current_active_player_id_unlocked(self) -> str | None:
        if self._active_index is None or not self._turn_order:
            return None
        if self._active_index >= len(self._turn_order):
            self._active_index = 0
        return self._turn_order[self._active_index]

    def _advance_turn_unlocked(self) -> None:
        if not self._turn_order:
            self._active_index = None
            return
        if self._active_index is None:
            self._active_index = 0
            return
        self._active_index = (self._active_index + 1) % len(self._turn_order)

    def _draw_word_unlocked(self) -> str:
        if len(self._words) == 1:
            self._last_word = self._words[0]
            return self._words[0]
        candidates = [w for w in self._words if w != self._last_word]
        word = random.choice(candidates)
        self._last_word = word
        return word
