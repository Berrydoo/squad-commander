import unittest
from dataclasses import FrozenInstanceError

from squad_commander.engine.state import GameState, Unit, UnitType, initial_state, record_event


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

        roles = [
            UnitType.INFANTRY, UnitType.INFANTRY, UnitType.INFANTRY,
            UnitType.HEAVY, UnitType.SCOUT, UnitType.MEDIC,
        ]
        for squad in ("blue", "red"):
            units = [unit for unit in state.units if unit.squad == squad]
            self.assertEqual([unit.unit_type for unit in units], roles)
            self.assertEqual([unit.unit_id for unit in units], [f"{squad}-{row}" for row in range(1, 7)])
        self.assertEqual(state.turn, 1)

    def test_seeded_deployment_uses_both_home_columns_without_overlap_or_water(self):
        layouts = set()
        for seed in range(100):
            with self.subTest(seed=seed):
                state = initial_state(seed)
                self.assertTrue(state.conditions.fog)
                locations = tuple((unit.row, unit.column) for unit in state.units)
                layouts.add(locations)
                self.assertEqual(len(set(locations)), 12)
                self.assertTrue(all(state.board[row][column] != "water" for row, column in locations))
                for squad, columns in (("blue", {0, 1}), ("red", {6, 7})):
                    self.assertEqual({unit.column for unit in state.units if unit.squad == squad}, columns)
        self.assertEqual(len(layouts), 100)


class TestEventHistory(unittest.TestCase):
    def test_keeps_last_30_events_without_mutating_the_previous_state(self):
        previous = GameState((), events=tuple(f"Event {i}" for i in range(30)))
        updated = record_event(previous, "Event 30")

        self.assertEqual(updated.events, tuple(f"Event {i}" for i in range(1, 31)))
        self.assertEqual(previous.events[0], "Event 0")
        self.assertEqual(previous.events[-1], "Event 29")
