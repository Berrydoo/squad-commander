import unittest
from dataclasses import replace

from squad_commander.engine.state import GameState, Unit, initial_state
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

    def test_defense_expires_on_the_defending_squads_next_turn(self):
        blue = Unit("blue-1", "blue", 1, 1, defending=True)
        start = GameState((blue,), acted_units=(blue.unit_id,))
        red_turn = end_turn(start)
        self.assertTrue(red_turn.units[0].defending)
        self.assertEqual(red_turn.acted_units, ())
        blue_turn = end_turn(red_turn)
        self.assertFalse(blue_turn.units[0].defending)

    def test_reinforcement_waits_while_original_square_is_occupied(self):
        start = initial_state(8)
        home, blocker, *others = start.units
        down = replace(home, health=0)
        blocking = replace(blocker, row=home.row, column=home.column)
        state = replace(start, units=(down, blocking, *others), active_squad="red")

        missed = end_turn(state)
        self.assertEqual(missed.units[0], down)
        self.assertEqual(missed.reinforced_squads, ())

        clear = replace(missed, units=(down, blocker, *others))
        reinforced = end_turn(end_turn(clear))
        self.assertEqual(reinforced.units[0], home)
        self.assertEqual(reinforced.reinforced_squads, ("blue",))
