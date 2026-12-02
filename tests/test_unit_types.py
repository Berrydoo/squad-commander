import unittest
from dataclasses import replace

from squad_commander.engine.actions import attack_unit, defend_unit, heal_unit, visible_squares
from squad_commander.engine.movement import move_unit
from squad_commander.engine.state import Conditions, GameState, Unit, UnitType, initial_state
from squad_commander.engine.turns import end_turn
from tests.terrain_fixtures import board_with


class UnitTypeTests(unittest.TestCase):
    def test_both_squads_start_at_role_specific_maximum_health(self):
        expected_health = (3, 3, 3, 4, 2, 3)
        units = initial_state().units
        for squad in ("blue", "red"):
            roster = tuple(unit for unit in units if unit.squad == squad)
            self.assertEqual(tuple(unit.health for unit in roster), expected_health)
            self.assertEqual(tuple(unit.max_health for unit in roster), expected_health)

    def test_healing_uses_target_role_maximum(self):
        medic = Unit("blue-6", "blue", 1, 1, unit_type=UnitType.MEDIC)
        for role, maximum in ((UnitType.SCOUT, 2), (UnitType.HEAVY, 4)):
            with self.subTest(role=role):
                ally = Unit("blue-1", "blue", 2, 2, health=maximum - 1, unit_type=role)
                state = GameState((medic, ally))
                healed = heal_unit(state, medic.unit_id, ally.unit_id)
                self.assertEqual(healed.units[1].health, maximum)
                rested = end_turn(end_turn(healed))
                with self.assertRaisesRegex(ValueError, "full health"):
                    heal_unit(rested, medic.unit_id, ally.unit_id)

    def test_scout_moves_three_diagonal_squares_heavy_moves_one_and_medic_two(self):
        for role, distance in ((UnitType.SCOUT, 3), (UnitType.HEAVY, 1), (UnitType.MEDIC, 2)):
            with self.subTest(role=role):
                state = GameState((Unit("blue-1", "blue", 1, 1, unit_type=role),))
                moved = move_unit(state, "blue-1", 1 + distance, 1 + distance)
                self.assertEqual((moved.units[0].row, moved.units[0].column), (1 + distance,) * 2)
                with self.assertRaisesRegex(ValueError, "Invalid move"):
                    move_unit(state, "blue-1", 2 + distance, 2 + distance)

    def test_heavy_can_enter_adjacent_mud(self):
        unit = Unit("blue-4", "blue", 1, 1, unit_type=UnitType.HEAVY)
        state = GameState((unit,), board=board_with((2, 2, "mud")))
        self.assertEqual(move_unit(state, unit.unit_id, 2, 2).units[0].row, 2)

    def test_scout_can_step_into_mud_after_one_normal_step(self):
        scout = Unit("blue-5", "blue", 1, 1, unit_type=UnitType.SCOUT)
        state = GameState((scout,), board=board_with((3, 3, "mud"), (4, 4, "mud")))
        moved = move_unit(state, scout.unit_id, 3, 3)
        self.assertEqual((moved.units[0].row, moved.units[0].column), (3, 3))
        self.assertEqual(moved.acted_units, (scout.unit_id,))
        with self.assertRaisesRegex(ValueError, "No open route"):
            move_unit(state, scout.unit_id, 4, 4)

    def test_scout_has_passive_vision_during_radio_interference_and_standard_combat(self):
        scout = Unit("blue-5", "blue", 1, 1, unit_type=UnitType.SCOUT)
        foe = Unit("red-1", "red", 2, 2)
        state = GameState((scout, foe), conditions=Conditions(fog=True, radio_interference=True))
        self.assertIn((4, 4), visible_squares(state))
        self.assertNotIn((5, 5), visible_squares(state))
        self.assertTrue(defend_unit(state, scout.unit_id).units[0].defending)
        self.assertEqual(attack_unit(state, scout.unit_id, foe.unit_id).units[1].health, 2)

    def test_heavy_deals_two_damage_and_fortification_absorbs_one(self):
        heavy = Unit("blue-4", "blue", 1, 1, unit_type=UnitType.HEAVY)
        foe = Unit("red-1", "red", 2, 2)
        state = GameState((heavy, foe))
        self.assertEqual(attack_unit(state, heavy.unit_id, foe.unit_id).units[1].health, 1)
        defeated = attack_unit(GameState((heavy, replace(foe, health=1))), heavy.unit_id, foe.unit_id)
        self.assertEqual(defeated.units[1].health, 0)
        self.assertEqual(defeated.winner, "blue")
        defended = GameState((heavy, replace(foe, defending=True)))
        attacked = attack_unit(defended, heavy.unit_id, foe.unit_id)
        self.assertEqual(attacked.units[1].health, 2)
        self.assertFalse(attacked.units[1].defending)
        self.assertIn("absorbed 1 damage", attacked.events[-1])

        fortified_at_one_hp = GameState((heavy, replace(foe, health=1, defending=True)))
        defeated = attack_unit(fortified_at_one_hp, heavy.unit_id, foe.unit_id)
        self.assertEqual(defeated.units[1].health, 0)
        self.assertEqual(defeated.winner, "blue")

    def test_heavy_deals_one_damage_through_hill_or_forest_cover(self):
        heavy = Unit("red-4", "red", 1, 1, unit_type=UnitType.HEAVY)
        for terrain in ("hill", "forest"):
            for health in (3, 1):
                with self.subTest(terrain=terrain, health=health):
                    defender = Unit("blue-3", "blue", 2, 2, health=health)
                    state = GameState(
                        (heavy, defender), active_squad="red", board=board_with((2, 2, terrain)),
                    )

                    hit = attack_unit(state, heavy.unit_id, defender.unit_id)

                    self.assertEqual(hit.units[1].health, health - 1)
                    self.assertTrue(hit.units[1].cover_spent)
                    self.assertIn(f"{terrain} cover absorbed 1 damage", hit.events[-1])
                    self.assertEqual(hit.winner, "red" if health == 1 else None)

    def test_heavy_damages_a_fortified_scout_even_on_a_hill(self):
        heavy = Unit("blue-4", "blue", 1, 1, unit_type=UnitType.HEAVY)
        scout = Unit("red-5", "red", 2, 2, unit_type=UnitType.SCOUT)
        for terrain in ("land", "hill"):
            with self.subTest(terrain=terrain):
                state = GameState(
                    (heavy, scout), active_squad="red", board=board_with((2, 2, terrain)),
                )
                fortified = end_turn(defend_unit(state, scout.unit_id))
                self.assertEqual(fortified.units[1].health, 2)
                self.assertTrue(fortified.units[1].defending)

                hit = attack_unit(fortified, heavy.unit_id, scout.unit_id)

                self.assertEqual(hit.units[1].health, 1)
                self.assertFalse(hit.units[1].defending)
                self.assertFalse(hit.units[1].cover_spent)

    def test_medic_heals_one_adjacent_ally_and_spends_its_action(self):
        medic = Unit("blue-6", "blue", 1, 1, unit_type=UnitType.MEDIC)
        ally = Unit("blue-1", "blue", 2, 2, health=1)
        state = GameState((medic, ally))
        healed = heal_unit(state, medic.unit_id, ally.unit_id)
        self.assertEqual(healed.units[1].health, 2)
        self.assertEqual(state.units[1].health, 1)
        self.assertEqual(healed.acted_units, (medic.unit_id,))
        with self.assertRaisesRegex(ValueError, "already acted"):
            heal_unit(healed, medic.unit_id, ally.unit_id)

    def test_wounded_medic_can_heal_itself_once_per_turn(self):
        medic = Unit("blue-6", "blue", 1, 1, health=1, unit_type=UnitType.MEDIC)
        state = GameState((medic,))

        healed = heal_unit(state, medic.unit_id, medic.unit_id)

        self.assertEqual(healed.units[0].health, 2)
        self.assertEqual(healed.acted_units, (medic.unit_id,))
        with self.assertRaisesRegex(ValueError, "already acted"):
            heal_unit(healed, medic.unit_id, medic.unit_id)

    def test_heal_rejects_unsupported_actors_and_targets(self):
        medic = Unit("blue-6", "blue", 1, 1, health=1, unit_type=UnitType.MEDIC)
        ally = Unit("blue-1", "blue", 2, 2)
        cases = (
            (ally, ally.unit_id, medic.unit_id, "Only medics"),
            (ally, medic.unit_id, ally.unit_id, "full health"),
            (replace(ally, row=4, health=2), medic.unit_id, ally.unit_id, "adjacent ally"),
            (replace(ally, health=0), medic.unit_id, ally.unit_id, "ally still in play"),
            (replace(ally, squad="red", health=2), medic.unit_id, ally.unit_id, "ally still in play"),
        )
        for target, actor_id, target_id, error in cases:
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                heal_unit(GameState((medic, target)), actor_id, target_id)
        full_health_medic = replace(medic, health=medic.max_health)
        with self.assertRaisesRegex(ValueError, "full health"):
            heal_unit(GameState((full_health_medic,)), medic.unit_id, medic.unit_id)

    def test_reinforcement_keeps_its_unit_type(self):
        state = initial_state()
        units = tuple(replace(unit, health=0) if unit.unit_id == "blue-5" else unit for unit in state.units)
        reinforced = end_turn(end_turn(replace(state, units=units)))
        self.assertEqual(reinforced.units[4], state.units[4])
