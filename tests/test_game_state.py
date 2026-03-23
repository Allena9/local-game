import unittest

from game_state import GameState


class GameStateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.state = GameState(["alpha", "beta", "gamma"])

    def test_start_and_secret_word_visibility(self) -> None:
        p1 = self.state.add_player("Alice")
        p2 = self.state.add_player("Bob")
        ok, _ = self.state.start()
        self.assertTrue(ok)

        public_state = self.state.get_public_state()
        self.assertIn(public_state["active_player"], {"Alice", "Bob"})
        self.assertNotIn("current_word", public_state)

        w1 = self.state.active_word_for_player(p1.player_id)
        w2 = self.state.active_word_for_player(p2.player_id)
        self.assertTrue((w1 is None) ^ (w2 is None))

    def test_correct_increments_score(self) -> None:
        p1 = self.state.add_player("Alice")
        self.state.add_player("Bob")
        ok, _ = self.state.start()
        self.assertTrue(ok)
        active = self.state.current_active_player()
        assert active is not None

        ok, _ = self.state.apply_correct(active.player_id)
        self.assertTrue(ok)
        scores = self.state.get_public_state()["scores"]
        self.assertEqual(scores[active.name], 1)

        non_active = p1.player_id if active.player_id != p1.player_id else "unknown"
        if non_active != "unknown":
            ok, _ = self.state.apply_correct(non_active)
            self.assertFalse(ok)

    def test_remove_active_player_keeps_game_running_with_remaining_players(self) -> None:
        p1 = self.state.add_player("Alice")
        self.state.add_player("Bob")
        ok, _ = self.state.start()
        self.assertTrue(ok)

        active = self.state.current_active_player()
        assert active is not None
        self.state.remove_player(active.player_id)

        public_state = self.state.get_public_state()
        self.assertEqual(public_state["status"], "running")
        self.assertEqual(public_state["connected_count"], 1)

        remaining_id = p1.player_id if p1.player_id != active.player_id else None
        if remaining_id is not None:
            self.assertIsNotNone(self.state.active_word_for_player(remaining_id))


if __name__ == "__main__":
    unittest.main()
