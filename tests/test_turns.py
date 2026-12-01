import unittest

from squad_commander.engine.state import GameState, initial_state
from squad_commander.engine.turns import end_turn


class TestEndTurn(unittest.TestCase):
    def test_end_turn_switches_blue_to_red_and_increments_turn(self):
        state = initial_state()

        next_state = end_turn(state)

        self.assertEqual(next_state.active_squad, "red")
        self.assertEqual(next_state.turn, 2)
        self.assertEqual(next_state.units, state.units)
        self.assertEqual(state.active_squad, "blue")
        self.assertEqual(state.turn, 1)

    def test_end_turn_switches_red_to_blue_and_increments_turn(self):
        state = GameState(units=(), turn=4, active_squad="red")

        next_state = end_turn(state)

        self.assertEqual(next_state.active_squad, "blue")
        self.assertEqual(next_state.turn, 5)
        self.assertEqual(next_state.units, state.units)
