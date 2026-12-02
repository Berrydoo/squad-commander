import unittest

from squad_commander.engine.movement import move_unit
from squad_commander.engine.state import GameState, Unit, UnitType, starting_units

from tests.terrain_fixtures import board_with


class TestMoveUnit(unittest.TestCase):
    def setUp(self):
        self.state = GameState(starting_units())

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
            move_unit(self.state, "blue-1", 1, 3)
        self.assertIn("Invalid move", str(context.exception))

    def test_move_unit_occupied_position(self):
        with self.assertRaises(ValueError) as context:
            move_unit(self.state, "blue-1", 2, 0)  # blue-2 is at (2, 0)
        self.assertIn("already occupied", str(context.exception))

    def test_move_unit_into_water(self):
        state = GameState((Unit("blue-1", "blue", 2, 2),), board=board_with((2, 3, "water")))

        with self.assertRaises(ValueError) as context:
            move_unit(state, "blue-1", 2, 3)

        self.assertIn("cannot move into water", str(context.exception))

    def test_can_move_one_or_two_squares_diagonally(self):
        for row, col in ((1, 3), (2, 2), (3, 3)):
            with self.subTest(row=row, col=col):
                state = GameState((Unit("blue-1", "blue", 1, 1),))
                moved = move_unit(state, "blue-1", row, col)
                self.assertEqual((moved.units[0].row, moved.units[0].column), (row, col))

    def test_two_square_move_cannot_jump_past_water_or_an_enemy(self):
        blue = Unit("blue-1", "blue", 1, 1)
        water = GameState((blue,), board=board_with((2, 2, "water")))
        occupied = GameState((blue, Unit("red-1", "red", 2, 2)))
        for state in (water, occupied):
            with self.assertRaisesRegex(ValueError, "No open route"):
                move_unit(state, "blue-1", 3, 3)

    def test_two_square_diagonal_can_pass_through_an_ally(self):
        actor = Unit("blue-1", "blue", 1, 1)
        ally = Unit("blue-2", "blue", 2, 2)
        state = GameState((actor, ally))

        updated = move_unit(state, actor.unit_id, 3, 3)

        self.assertEqual((updated.units[0].row, updated.units[0].column), (3, 3))
        self.assertEqual(updated.units[1], ally)
        self.assertEqual(updated.acted_units, (actor.unit_id,))

    def test_diagonal_corner_is_closed_by_an_enemy_and_water(self):
        blue = Unit("blue-1", "blue", 1, 1)
        board = board_with((2, 1, "water"))
        ally = GameState((blue, Unit("blue-2", "blue", 1, 2)), board=board)
        self.assertEqual(move_unit(ally, blue.unit_id, 2, 2).units[0].column, 2)

        enemy = GameState((blue, Unit("red-1", "red", 1, 2)), board=board)
        with self.assertRaisesRegex(ValueError, "No open route"):
            move_unit(enemy, blue.unit_id, 2, 2)

    def test_scout_can_move_diagonally_between_two_water_tiles(self):
        scout = Unit("blue-5", "blue", 5, 1, unit_type=UnitType.SCOUT)
        # Water at (3, 1) closes the three-step detour around the corner.
        board = board_with(
            (3, 1, "water"), (4, 1, "water"), (5, 2, "water"), (5, 3, "water"), (4, 3, "forest"),
        )
        state = GameState((scout,), board=board)
        for destination in ((4, 2), (4, 3)):
            with self.subTest(destination=destination):
                moved = move_unit(state, scout.unit_id, *destination).units[0]
                self.assertEqual((moved.row, moved.column), destination)

    def test_entering_mud_diagonally_uses_the_whole_move(self):
        unit = Unit("blue-1", "blue", 1, 1)
        near = GameState((unit,), board=board_with((2, 2, "mud")))
        far = GameState((unit,), board=board_with((3, 3, "mud")))
        self.assertEqual(move_unit(near, "blue-1", 2, 2).units[0].column, 2)
        with self.assertRaisesRegex(ValueError, "No open route"):
            move_unit(near, "blue-1", 3, 3)
        with self.assertRaisesRegex(ValueError, "No open route"):
            move_unit(far, "blue-1", 3, 3)

    def test_move_nonexistent_unit(self):
        with self.assertRaises(ValueError) as context:
            move_unit(self.state, "nonexistent-unit", 1, 0)
        self.assertIn("not found", str(context.exception))
