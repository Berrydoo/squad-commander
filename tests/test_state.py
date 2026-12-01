import unittest
from dataclasses import FrozenInstanceError

from squad_commander.engine.state import GameState, Unit, initial_state


class TestUnit(unittest.TestCase):
    def test_unit_stores_its_attributes(self):
        unit = Unit("blue-1", "blue", 1, 0)

        self.assertEqual(unit.unit_id, "blue-1")
        self.assertEqual(unit.squad, "blue")
        self.assertEqual(unit.row, 1)
        self.assertEqual(unit.column, 0)

    def test_unit_is_immutable(self):
        unit = Unit("blue-1", "blue", 1, 0)

        with self.assertRaises(FrozenInstanceError):
            unit.row = 2


class TestGameState(unittest.TestCase):
    def test_game_state_stores_units_and_defaults_turn_to_one(self):
        units = (Unit("blue-1", "blue", 1, 0),)

        state = GameState(units)

        self.assertEqual(state.units, units)
        self.assertEqual(state.turn, 1)

    def test_game_state_is_immutable(self):
        state = GameState(())

        with self.assertRaises(FrozenInstanceError):
            state.turn = 2


class TestInitialState(unittest.TestCase):
    def test_initial_state_contains_six_units_per_squad(self):
        state = initial_state()

        expected_units = tuple(
            Unit(f"blue-{row}", "blue", row, 0)
            for row in range(1, 7)
        ) + tuple(
            Unit(f"red-{row}", "red", row, 7)
            for row in range(1, 7)
        )

        self.assertEqual(state.units, expected_units)
        self.assertEqual(state.turn, 1)
