import unittest
from random import Random

from squad_commander.engine.state import deployment_squares, initial_state
from squad_commander.engine.terrain import BOARD_SIZE, connected_land, generate_board, neighbors, water_cluster

from tests.terrain_fixtures import board_with


class TerrainTests(unittest.TestCase):
    def test_same_seed_replays_the_board_and_other_seeds_change_it(self):
        self.assertEqual(initial_state(24), initial_state(24))
        self.assertNotEqual(initial_state(24).board, initial_state(25).board)

    def test_water_forms_small_separate_groups_without_cutting_off_land(self):
        for seed in range(100):
            with self.subTest(seed=seed):
                board = generate_board(seed)
                water = {
                    (r, c) for r in range(BOARD_SIZE) for c in range(BOARD_SIZE)
                    if board[r][c] == "water"
                }
                self.assertTrue(connected_land(water))
                groups = []
                while water:
                    frontier = [water.pop()]
                    size = 0
                    while frontier:
                        size += 1
                        adjacent = water.intersection(neighbors(*frontier.pop()))
                        water.difference_update(adjacent)
                        frontier.extend(adjacent)
                    groups.append(size)
                self.assertEqual(len(groups), 3)
                self.assertTrue(all(size in (2, 3) for size in groups))
                self.assertTrue(all(row[0] == row[-1] == "land" for row in board))

    def test_each_map_has_hills_forests_and_scattered_mud(self):
        for seed in (8, 19):
            tiles = [tile for row in generate_board(seed) for tile in row]
            self.assertEqual(tiles.count("hill"), 6)
            self.assertEqual(tiles.count("forest"), 7)
            self.assertEqual(tiles.count("mud"), 6)

    def test_deployment_uses_dry_column_when_other_column_is_flooded(self):
        board = board_with(*((row, 1, "water") for row in range(BOARD_SIZE)))
        squares = deployment_squares(Random(5), board, edge=0, inner=1, count=6)
        self.assertEqual(len(set(squares)), 6)
        self.assertEqual({column for _, column in squares}, {0})

    def test_water_cluster_reports_when_no_safe_pair_exists(self):
        isolated_candidates = [(0, 1), (0, 3), (0, 5)]
        with self.assertRaisesRegex(RuntimeError, "Could not place a water cluster"):
            water_cluster(Random(5), isolated_candidates, set())
