import unittest
from dataclasses import replace

from squad_commander.engine.actions import attack_unit, defend_unit, scout_unit, visible_squares
from squad_commander.engine.movement import move_unit
from squad_commander.engine.scenario import set_condition
from squad_commander.engine.state import (
    Condition, Conditions, GameState, Unit, UnitType, initial_state, starting_units,
)
from squad_commander.engine.turns import end_turn
from tests.terrain_fixtures import board_with


class GameRulesTests(unittest.TestCase):
    def test_only_active_squad_moves_and_each_unit_moves_once(self):
        start = GameState(starting_units())
        with self.assertRaisesRegex(ValueError, "Blue's turn"):
            move_unit(start, "red-1", 1, 6)
        moved = move_unit(start, "blue-1", 1, 1)
        self.assertEqual(moved, move_unit(start, "blue-1", 1, 1))
        self.assertEqual(start.acted_units, ())
        with self.assertRaisesRegex(ValueError, "already acted"):
            move_unit(moved, "blue-1", 1, 2)
        red_turn = end_turn(moved)
        self.assertEqual(red_turn.acted_units, ())
        self.assertEqual(red_turn.moved_only_units, ())
        self.assertEqual(move_unit(red_turn, "red-1", 1, 6).acted_units, ("red-1",))

    def test_unit_can_move_then_attack_once(self):
        state = GameState((Unit("blue-1", "blue", 1, 1), Unit("red-1", "red", 3, 3)))
        moved = move_unit(state, "blue-1", 2, 2)
        self.assertEqual(moved.moved_only_units, ("blue-1",))
        with self.assertRaisesRegex(ValueError, "already acted"):
            defend_unit(moved, "blue-1")

        attacked = attack_unit(moved, "blue-1", "red-1")

        self.assertEqual(attacked.units[1].health, 2)
        self.assertEqual(attacked.acted_units, ("blue-1",))
        self.assertEqual(attacked.moved_only_units, ())
        with self.assertRaisesRegex(ValueError, "already acted"):
            attack_unit(attacked, "blue-1", "red-1")

    def test_attack_without_moving_finishes_unit_turn(self):
        state = GameState((Unit("blue-1", "blue", 2, 2), Unit("red-1", "red", 3, 3)))
        attacked = attack_unit(state, "blue-1", "red-1")
        self.assertEqual(attacked.units[1].health, 2)
        with self.assertRaisesRegex(ValueError, "already acted"):
            move_unit(attacked, "blue-1", 2, 1)

    def test_defend_blocks_one_adjacent_hit(self):
        start = GameState((Unit("blue-1", "blue", 3, 2), Unit("red-1", "red", 3, 3)))
        defended = defend_unit(start, "blue-1")
        self.assertTrue(defended.units[0].defending)
        attacked = attack_unit(end_turn(defended), "red-1", "blue-1")
        self.assertEqual(attacked.units[0].health, 3)
        self.assertFalse(attacked.units[0].defending)

    def test_attack_requires_adjacent_opponent(self):
        start = initial_state()
        with self.assertRaisesRegex(ValueError, "adjacent"):
            attack_unit(start, "blue-1", "red-1")
        with self.assertRaisesRegex(ValueError, "opposing unit"):
            attack_unit(start, "blue-1", "blue-2")

    def test_diagonal_enemy_can_be_seen_in_fog_and_attacked(self):
        start = GameState((Unit("blue-1", "blue", 2, 2), Unit("red-1", "red", 3, 3)))
        fog = set_condition(start, Condition.FOG, True)
        self.assertIn((3, 3), visible_squares(fog))
        self.assertEqual(attack_unit(fog, "blue-1", "red-1").units[1].health, 2)

    def test_disabling_last_opponent_ends_game(self):
        start = GameState((Unit("blue-1", "blue", 3, 2), Unit("red-1", "red", 3, 3, health=1)))
        finished = attack_unit(start, "blue-1", "red-1")
        self.assertEqual(finished.units[1].health, 0)
        self.assertEqual(finished.winner, "blue")
        with self.assertRaisesRegex(ValueError, "game is over"):
            end_turn(finished)

    def test_hills_and_forests_absorb_one_hit_each_turn_without_moving(self):
        for terrain in ("hill", "forest"):
            with self.subTest(terrain=terrain):
                blue = Unit("blue-1", "blue", 3, 2)
                ally = Unit("blue-2", "blue", 2, 3)
                red = Unit("red-1", "red", 3, 3)
                state = GameState((blue, red, ally), board=board_with((3, 3, terrain)))
                first = attack_unit(state, blue.unit_id, red.unit_id)
                self.assertEqual(first.units[1].health, red.health)
                self.assertTrue(first.units[1].cover_spent)
                second = attack_unit(first, ally.unit_id, red.unit_id)
                self.assertEqual(second.units[1].health, red.health - 1)
                next_turn = end_turn(second)
                self.assertFalse(next_turn.units[1].cover_spent)
                third = attack_unit(end_turn(next_turn), blue.unit_id, red.unit_id)
                self.assertEqual(third.units[1].health, second.units[1].health)
                self.assertTrue(third.units[1].cover_spent)

    def test_hill_extends_vision_in_fog(self):
        unit = Unit("blue-3", "blue", 3, 2)
        plain = GameState((unit,))
        hill = replace(plain, board=board_with((3, 2, "hill")))
        self.assertEqual(len(visible_squares(plain)), 64)
        self.assertNotIn((3, 4), visible_squares(set_condition(plain, Condition.FOG, True)))
        fogged_hill = set_condition(hill, Condition.FOG, True)
        self.assertIn((3, 4), visible_squares(fogged_hill))
        self.assertNotIn((3, 5), visible_squares(fogged_hill))

    def test_fog_scouting_and_radio_interference(self):
        state = GameState((Unit("blue-2", "blue", 2, 0), Unit("blue-3", "blue", 3, 0)))
        fog = set_condition(state, Condition.FOG, True)
        self.assertNotIn((3, 3), visible_squares(fog))
        scouted = scout_unit(fog, "blue-3")
        self.assertIn((3, 3), visible_squares(scouted))
        interference = set_condition(scouted, Condition.RADIO_INTERFERENCE, True)
        self.assertNotIn((3, 3), visible_squares(interference))
        with self.assertRaisesRegex(ValueError, "Radio interference"):
            scout_unit(interference, "blue-2")

    def test_scouting_expires_before_next_turn_for_the_unit(self):
        scouted = scout_unit(initial_state(), "blue-3")
        self.assertFalse(end_turn(end_turn(scouted)).units[2].scouting)

    def test_muddy_weather_turns_marked_ground_to_mud(self):
        unit = Unit("blue-1", "blue", 2, 1)
        start = GameState((unit,), board=board_with((3, 2, "wet_ground")))
        self.assertEqual(move_unit(start, unit.unit_id, 4, 3).units[0].column, 3)
        muddy = set_condition(start, Condition.MUD, True)
        with self.assertRaisesRegex(ValueError, "No open route"):
            move_unit(muddy, unit.unit_id, 4, 3)

    def test_delay_defers_reinforcement_and_only_one_is_available(self):
        start = initial_state()
        damaged = replace(start, units=(replace(start.units[0], health=0), *start.units[1:]))
        delayed = set_condition(damaged, Condition.REINFORCEMENT_DELAY, True)
        missed_turn = end_turn(end_turn(delayed))
        self.assertEqual(missed_turn.units[0].health, 0)
        cleared = set_condition(missed_turn, Condition.REINFORCEMENT_DELAY, False)
        reinforced = end_turn(end_turn(cleared))
        self.assertEqual(reinforced.units[0], start.units[0])
        self.assertEqual(reinforced.reinforced_squads, ("blue",))
        disabled_again = replace(
            reinforced, units=(replace(reinforced.units[0], health=0), *reinforced.units[1:])
        )
        self.assertEqual(end_turn(end_turn(disabled_again)).units[0].health, 0)

    def test_defeated_units_cannot_act_or_be_attacked_and_do_not_block_movement(self):
        blue = Unit("blue-1", "blue", 1, 1)
        defeated_ally = Unit("blue-2", "blue", 3, 3, health=0)
        defeated_enemy = Unit("red-1", "red", 2, 2, health=0)
        state = GameState((blue, defeated_ally, defeated_enemy))
        with self.assertRaisesRegex(ValueError, "out of play"):
            defend_unit(state, defeated_ally.unit_id)
        with self.assertRaisesRegex(ValueError, "opposing unit still in play"):
            attack_unit(state, blue.unit_id, defeated_enemy.unit_id)
        moved = move_unit(state, blue.unit_id, defeated_enemy.row, defeated_enemy.column)
        self.assertEqual((moved.units[0].row, moved.units[0].column), (2, 2))

    def test_defeated_scout_does_not_reveal_tiles_in_fog(self):
        scout = Unit("blue-5", "blue", 4, 4, unit_type=UnitType.SCOUT)
        infantry = Unit("blue-1", "blue", 0, 0)
        fog = Conditions(fog=True)
        self.assertIn((4, 4), visible_squares(GameState((scout, infantry), conditions=fog)))
        defeated = replace(scout, health=0)
        self.assertNotIn((4, 4), visible_squares(GameState((defeated, infantry), conditions=fog)))

    def test_scout_with_passive_vision_rejects_redundant_scout_action(self):
        scout = Unit("blue-5", "blue", 1, 1, unit_type=UnitType.SCOUT)
        state = GameState((scout,))
        with self.assertRaisesRegex(ValueError, "already have three-square vision"):
            scout_unit(state, scout.unit_id)
        self.assertEqual(state.acted_units, ())

    def test_condition_toggle_records_only_changes_and_preserves_other_conditions(self):
        start = initial_state()
        self.assertIs(set_condition(start, Condition.FOG, True), start)
        muddy = set_condition(start, Condition.MUD, True)
        self.assertTrue(muddy.conditions.mud)
        self.assertTrue(muddy.conditions.fog)
        self.assertEqual(muddy.events, ("Mud enabled.",))
        self.assertIs(set_condition(muddy, Condition.MUD, True), muddy)
        cleared = set_condition(muddy, Condition.MUD, False)
        self.assertEqual(cleared.conditions, start.conditions)
        self.assertEqual(cleared.events, ("Mud enabled.", "Mud cleared."))
        with self.assertRaisesRegex(ValueError, "game is over"):
            set_condition(replace(cleared, winner="blue"), Condition.MUD, True)

    def test_red_can_view_its_own_side_during_blue_turn(self):
        blue = Unit("blue-1", "blue", 0, 0)
        red = Unit("red-1", "red", 7, 7)
        state = GameState((blue, red), conditions=Conditions(fog=True))

        self.assertEqual(state.active_squad, "blue")
        self.assertEqual(visible_squares(state), visible_squares(state, viewer="blue"))

        red_view = visible_squares(state, viewer="red")
        self.assertIn((7, 7), red_view)
        self.assertNotIn((0, 0), red_view) 