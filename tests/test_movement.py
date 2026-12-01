import unittest

from squad_commander.engine.movement import move_unit
from squad_commander.engine.state import initial_state

class test_MoveUnit(unittest.TestCase):
    def setUp(self):
        self.state = initial_state()

    def test_move_unit_success(self):
        new_state = move_unit(self.state, "blue-1", 1, 1)
        moved_unit = next(u for u in new_state.units if u.unit_id == "blue-1")
        self.assertEqual(moved_unit.row, 1)
        self.assertEqual(moved_unit.column, 1)

    def test_move_unit_out_of_bounds(self):
        with self.assertRaises(ValueError) as context:
            move_unit(self.state, "blue-1", -1, 0)
        self.assertIn("out of bounds", str(context.exception))

    def test_move_unit_invalid_distance(self):
        with self.assertRaises(ValueError) as context:
            move_unit(self.state, "blue-1", 1, 2)
        self.assertIn("Invalid move", str(context.exception))

    def test_move_unit_occupied_position(self):
        with self.assertRaises(ValueError) as context:
            move_unit(self.state, "blue-1", 2, 0)  # blue-2 is at (2, 0)
        self.assertIn("already occupied", str(context.exception))

    def test_move_nonexistent_unit(self):
        with self.assertRaises(ValueError) as context:
            move_unit(self.state, "nonexistent-unit", 1, 0)
        self.assertIn("not found", str(context.exception))