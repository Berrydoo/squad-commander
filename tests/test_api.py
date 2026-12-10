import asyncio
import json
import unittest
from dataclasses import replace

from squad_commander.api.main import create_app
from squad_commander.engine.state import Conditions, GameState, Unit, UnitType
from tests.terrain_fixtures import board_with


class GameApiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.app = create_app(seed=8)

    @property
    def game(self):
        return self.app.state.match.game

    @game.setter
    def game(self, game):
        self.app.state.match = replace(self.app.state.match, game=game)

    @staticmethod
    def match_version(snapshot):
        return {"match_id": snapshot["match_id"], "revision": snapshot["revision"]}

    async def command(self, method, path, payload=None):
        status, snapshot = await self.request("GET", "/api/game")
        self.assertEqual(status, 200)
        return await self.request(method, path, {**self.match_version(snapshot), **(payload or {})})

    async def request(self, method, path, payload=None):
        body = b"" if payload is None else json.dumps(payload).encode()
        messages = []
        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": [(b"content-type", b"application/json")] if body else [],
            "root_path": "",
            "client": ("127.0.0.1", 1234),
            "server": ("127.0.0.1", 80),
        }

        async def receive():
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message):
            messages.append(message)

        await self.app(scope, receive, send)
        start = messages[0]
        raw = b"".join(message.get("body", b"") for message in messages[1:])
        content_type = dict(start["headers"]).get(b"content-type", b"")
        return start["status"], json.loads(raw) if b"application/json" in content_type else raw

    async def test_red_board_view_during_blue_turn(self):
        self.game = GameState(
            (Unit("blue-1", "blue", 0, 0), Unit("red-1", "red", 7, 7)),
            conditions=Conditions(fog=True),
            acted_units=("blue-1",),
            moved_only_units=("blue-1",),
            events=("Blue moved.",),
        )

        status, board = await self.request("GET", "/api/game/views/red")

        self.assertEqual(status, 200)
        self.assertEqual(board["active_squad"], "blue")
        self.assertEqual([unit["unit_id"] for unit in board["units"]], ["red-1"])
        self.assertEqual(board["acted_units"], [])
        self.assertEqual(board["moved_only_units"], [])
        self.assertEqual(board["events"], [])

        status, _ = await self.request("GET", "/api/game/views/green")
        self.assertEqual(status, 422)

    async def test_legal_attacks_list_excludes_ineligible_and_nonadjacent_units(self):
        self.game = GameState(
            (
                Unit("red-1", "red", 6, 7),
                Unit("red-2", "red", 6, 6),
                Unit("red-3", "red", 7, 6, health=0),
                Unit("red-4", "red", 5, 7, unit_type=UnitType.HEAVY),
                Unit("blue-1", "blue", 4, 0),
                Unit("blue-2", "blue", 7, 5, health=0),
                Unit("blue-5", "blue", 7, 7),
            ),
            active_squad="red",
            conditions=Conditions(fog=True),
            acted_units=("red-1", "red-2"),
            moved_only_units=("red-2",),
        )
        status, board = await self.request("GET", "/api/game/views/red")
        self.assertEqual(status, 200)
        self.assertFalse(board["visibility"][4][0])
        self.assertEqual(board["legal_attacks"], [{"unit_id": "red-2", "target_id": "blue-5"}])

        status, other_view = await self.request("GET", "/api/game/views/blue")
        self.assertEqual(status, 200)
        self.assertEqual(other_view["legal_attacks"], [])

        status, attacked = await self.request(
            "POST", "/api/actions",
            {**self.match_version(board), "action": "attack", **board["legal_attacks"][0]},
        )
        self.assertEqual(status, 200)
        self.assertEqual(attacked["legal_attacks"], [])

    async def test_legal_moves_respect_pathfinding_and_unit_eligibility(self):
        self.game = GameState(
            (
                Unit("blue-1", "blue", 2, 2),
                Unit("blue-2", "blue", 2, 3),
                Unit("blue-3", "blue", 3, 3, health=0),
                Unit("blue-4", "blue", 5, 5, unit_type=UnitType.HEAVY),
                Unit("red-1", "red", 1, 1),
            ),
            acted_units=("blue-2",),
            moved_only_units=("blue-2",),
            board=board_with((2, 1, "mud"), (1, 2, "water")),
        )
        status, board = await self.request("GET", "/api/game/views/blue")
        self.assertEqual(status, 200)
        moves = board["legal_moves"]
        self.assertEqual(set(moves), {"blue-1", "blue-4"})
        self.assertIn([2, 1], moves["blue-1"])
        self.assertIn([2, 4], moves["blue-1"])
        for square in ([2, 2], [2, 3], [1, 2], [1, 1], [2, 5]):
            self.assertNotIn(square, moves["blue-1"])
        self.assertIn([4, 4], moves["blue-4"])
        self.assertNotIn([3, 3], moves["blue-4"])

        status, inactive = await self.request("GET", "/api/game/views/red")
        self.assertEqual(status, 200)
        self.assertEqual(inactive["legal_moves"], {})

        status, moved = await self.request(
            "POST", "/api/moves",
            {**self.match_version(board), "unit_id": "blue-1", "row": 2, "column": 4},
        )
        self.assertEqual(status, 200)
        self.assertNotIn("blue-1", moved["legal_moves"])

    async def test_legal_moves_do_not_reveal_hidden_enemy_positions(self):
        blue = Unit("blue-1", "blue", 2, 2)
        red = Unit("red-1", "red", 2, 4)
        self.game = GameState((blue, red), conditions=Conditions(fog=True))
        status, near = await self.request("GET", "/api/game/views/blue")
        self.assertEqual(status, 200)
        self.assertFalse(near["visibility"][2][4])
        self.assertNotIn([2, 4], near["legal_moves"]["blue-1"])
        self.assertIn([2, 3], near["legal_moves"]["blue-1"])

        self.game = replace(self.game, units=(blue, replace(red, row=7, column=7)))
        status, far = await self.request("GET", "/api/game/views/blue")
        self.assertEqual(status, 200)
        self.assertEqual(near["legal_moves"], far["legal_moves"])

    async def test_home_board_and_schema(self):
        status, html = await self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b'id="end-turn"', html)
        self.assertIn(b'id="agent-log"', html)
        status, board = await self.request("GET", "/api/game")
        self.assertEqual(status, 200)
        self.assertEqual((board["board_size"], board["turn"], len(board["units"])), (8, 1, 6))
        self.assertTrue(board["conditions"]["fog"])
        self.assertEqual({unit["squad"] for unit in board["units"]}, {"blue"})
        self.assertEqual(
            [(unit["unit_type"], unit["health"], unit["max_health"]) for unit in board["units"][3:5]],
            [("heavy", 4, 4), ("scout", 2, 2)],
        )
        self.assertNotIn("seed", board)
        self.assertEqual(board["revision"], 0)
        terrain = {tile for row in board["terrain"] for tile in row}
        self.assertEqual(terrain, {"land", "water", "mud", "hill", "forest"})
        self.assertEqual(board["agent_activity"], [])
        status, schema = await self.request("GET", "/openapi.json")
        self.assertEqual(status, 200)
        self.assertIn("/api/actions", schema["paths"])

    async def test_home_links_to_served_stylesheet(self):
        status, html = await self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b'<link rel="stylesheet" href="styles.css">', html)
        self.assertNotIn(b"<style>", html)
        status, styles = await self.request("GET", "/styles.css")
        self.assertEqual(status, 200)
        self.assertIn(b"#board {", styles)

    async def test_move_turn_stale_request_and_reset(self):
        self.game = GameState((Unit("blue-1", "blue", 1, 0),))
        status, moved = await self.command(
            "POST", "/api/moves", {"unit_id": "blue-1", "row": 1, "column": 1},
        )
        self.assertEqual(status, 200)
        self.assertEqual(moved["units"][0]["column"], 1)
        status, switched = await self.command("POST", "/api/turns/end")
        self.assertEqual(status, 200)
        self.assertEqual((switched["turn"], switched["active_squad"]), (2, "red"))
        status, _ = await self.request("POST", "/api/turns/end", self.match_version(moved))
        self.assertEqual(status, 409)
        status, _ = await self.command(
            "POST", "/api/moves", {"unit_id": "blue-1", "row": 1, "column": 2},
        )
        self.assertEqual(status, 400)
        self.assertEqual(await self.request("GET", "/api/game"), (200, switched))
        status, cleared = await self.command("PUT", "/api/conditions/fog", {"enabled": False})
        self.assertEqual(status, 200)
        self.assertFalse(cleared["conditions"]["fog"])
        status, reset = await self.command("POST", "/api/game/reset")
        self.assertEqual(status, 200)
        self.assertEqual(reset["turn"], 1)
        self.assertTrue(reset["conditions"]["fog"])
        self.assertEqual({unit["column"] for unit in reset["units"]}, {0, 1})
        self.assertNotIn("seed", reset)
        self.assertNotEqual(reset["match_id"], cleared["match_id"])
        self.assertEqual(reset["revision"], 0)
        self.assertEqual(await self.request("GET", "/api/game"), (200, reset))

    async def test_game_master_fog_and_scouting_hide_and_reveal_units(self):
        self.game = GameState((
            Unit("blue-3", "blue", 3, 2),
            Unit("red-3", "red", 3, 5),
        ))
        status, fog = await self.command("PUT", "/api/conditions/fog", {"enabled": True})
        self.assertEqual(status, 200)
        self.assertEqual([unit["unit_id"] for unit in fog["units"]], ["blue-3"])
        self.assertFalse(fog["visibility"][3][5])
        status, scout = await self.command("POST", "/api/actions", {"action": "scout", "unit_id": "blue-3"})
        self.assertEqual(status, 200)
        self.assertTrue(scout["visibility"][3][5])
        self.assertEqual(len(scout["units"]), 2)

    async def test_diagonal_move_and_attack_use_the_existing_endpoints(self):
        self.game = GameState((
            Unit("blue-1", "blue", 2, 2),
            Unit("blue-2", "blue", 0, 0),
            Unit("red-1", "red", 3, 3),
        ))
        status, moved = await self.command("POST", "/api/moves", {"unit_id": "blue-2", "row": 1, "column": 1})
        self.assertEqual(status, 200)
        self.assertEqual((moved["units"][1]["row"], moved["units"][1]["column"]), (1, 1))
        status, attacked = await self.command(
            "POST", "/api/actions", {"action": "attack", "unit_id": "blue-1", "target_id": "red-1"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(attacked["units"][2]["health"], 2)
        self.assertEqual(attacked["attack_impact"], {
            "revision": attacked["revision"], "row": 3, "column": 3, "blocked": False,
        })

    async def test_attack_impact_distinguishes_blocked_hits_and_survives_defeat(self):
        self.game = GameState((
            Unit("blue-1", "blue", 2, 2),
            Unit("blue-2", "blue", 3, 2),
            Unit("red-1", "red", 3, 3, health=1, defending=True),
        ))
        attack = {"action": "attack", "unit_id": "blue-1", "target_id": "red-1"}
        status, blocked = await self.command("POST", "/api/actions", attack)
        self.assertEqual(status, 200)
        self.assertTrue(blocked["attack_impact"]["blocked"])

        status, defeated = await self.command("POST", "/api/actions", {**attack, "unit_id": "blue-2"})
        self.assertEqual(status, 200)
        self.assertNotIn("red-1", [unit["unit_id"] for unit in defeated["units"]])
        self.assertEqual(defeated["attack_impact"], {
            "revision": defeated["revision"], "row": 3, "column": 3, "blocked": False,
        })
        self.assertEqual(await self.request("GET", "/api/game"), (200, defeated))
        status, reset = await self.command("POST", "/api/game/reset")
        self.assertEqual(status, 200)
        self.assertIsNone(reset["attack_impact"])

    async def test_medic_heals_ally_through_action_endpoint(self):
        self.game = GameState((
            Unit("blue-6", "blue", 1, 1, unit_type=UnitType.MEDIC),
            Unit("blue-1", "blue", 2, 2, health=2),
        ))
        status, game = await self.command(
            "POST", "/api/actions", {"action": "heal", "unit_id": "blue-6", "target_id": "blue-1"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(game["units"][0]["unit_type"], "medic")
        self.assertEqual(game["units"][0]["movement_points"], 2)
        self.assertEqual(game["units"][1]["health"], 3)
        self.assertEqual(game["acted_units"], ["blue-6"])

    async def test_medic_heals_itself_through_action_endpoint(self):
        medic = Unit("blue-6", "blue", 1, 1, health=2, unit_type=UnitType.MEDIC)
        self.game = GameState((medic,))
        status, game = await self.command(
            "POST", "/api/actions",
            {"action": "heal", "unit_id": medic.unit_id, "target_id": medic.unit_id},
        )
        self.assertEqual(status, 200)
        self.assertEqual(game["units"][0]["health"], 3)
        self.assertEqual(game["acted_units"], [medic.unit_id])

    async def test_same_unit_can_move_then_attack_through_api(self):
        self.game = GameState((
            Unit("blue-1", "blue", 1, 1), Unit("red-1", "red", 3, 3),
        ))
        status, moved = await self.command(
            "POST", "/api/moves", {"unit_id": "blue-1", "row": 2, "column": 2},
        )
        self.assertEqual(status, 200)
        self.assertEqual(moved["moved_only_units"], ["blue-1"])

        status, attacked = await self.request(
            "POST", "/api/actions", {
                **self.match_version(moved), "action": "attack",
                "unit_id": "blue-1", "target_id": "red-1",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(attacked["turn"], moved["turn"])
        self.assertEqual(attacked["units"][1]["health"], 2)
        self.assertEqual(attacked["moved_only_units"], [])

    async def test_infantry_can_detour_around_mud_through_api(self):
        unit = Unit("blue-1", "blue", 2, 1)
        ally = Unit("blue-2", "blue", 3, 2)
        self.game = GameState((unit, ally), board=board_with((2, 2, "mud"), (1, 2, "water")))
        status, game = await self.command(
            "POST", "/api/moves", {"unit_id": unit.unit_id, "row": 2, "column": 3},
        )
        self.assertEqual(status, 200, game)
        self.assertEqual((game["units"][0]["row"], game["units"][0]["column"]), (2, 3))
        self.assertEqual(game["acted_units"], [unit.unit_id])

    async def test_scout_can_enter_weather_mud_after_one_normal_step(self):
        scout = Unit("blue-5", "blue", 1, 1, unit_type=UnitType.SCOUT)
        self.game = GameState(
            (scout,), board=board_with((3, 3, "wet_ground")), conditions=Conditions(mud=True),
        )
        status, game = await self.command(
            "POST", "/api/moves", {"unit_id": scout.unit_id, "row": 3, "column": 3},
        )
        self.assertEqual(status, 200, game)
        self.assertEqual(game["terrain"][3][3], "mud")
        self.assertEqual((game["units"][0]["row"], game["units"][0]["column"]), (3, 3))

    async def test_rejected_move_does_not_consume_action(self):
        self.game = replace(
            self.game,
            units=(Unit("blue-1", "blue", 1, 2), Unit("red-1", "red", 1, 7)),
            board=board_with((1, 3, "water")),
        )
        before = await self.request("GET", "/api/game")
        status, error = await self.command("POST", "/api/moves", {"unit_id": "blue-1", "row": 1, "column": 3})
        self.assertEqual(status, 400)
        self.assertIn("water", error["detail"])
        self.assertEqual(await self.request("GET", "/api/game"), before)

    async def test_targeted_actions_require_a_target_and_preserve_state(self):
        before = await self.request("GET", "/api/game")
        for action in ("attack", "heal"):
            with self.subTest(action=action):
                status, error = await self.command(
                    "POST", "/api/actions", {"action": action, "unit_id": "blue-1"},
                )
                self.assertEqual(status, 400)
                self.assertIn("target", error["detail"].lower())
                self.assertEqual(await self.request("GET", "/api/game"), before)

    async def test_invalid_request_fields_do_not_change_the_game(self):
        cases = (
            ("POST", "/api/moves", {"unit_id": "blue-1", "row": "2", "column": 1}, "row"),
            ("POST", "/api/actions", {"action": "wait", "unit_id": "blue-1"}, "action"),
            ("PUT", "/api/conditions/fog", {"enabled": "false"}, "enabled"),
            ("PUT", "/api/conditions/unknown", {"enabled": True}, "condition"),
        )
        before = await self.request("GET", "/api/game")
        for method, path, body, invalid_field in cases:
            with self.subTest(path=path, field=invalid_field):
                status, error = await self.request(method, path, body)
                self.assertEqual(status, 422)
                self.assertIn(invalid_field, [item["loc"][-1] for item in error["detail"]])
                self.assertEqual(await self.request("GET", "/api/game"), before)

    async def test_defend_endpoint_uses_the_action_and_rejects_repeat(self):
        status, game = await self.command(
            "POST", "/api/actions", {"action": "defend", "unit_id": "blue-1"},
        )
        self.assertEqual(status, 200, game)
        unit = next(unit for unit in game["units"] if unit["unit_id"] == "blue-1")
        self.assertTrue(unit["defending"])
        self.assertEqual(game["acted_units"], ["blue-1"])
        status, error = await self.command(
            "POST", "/api/actions", {"action": "defend", "unit_id": "blue-1"},
        )
        self.assertEqual(status, 400)
        self.assertIn("already acted", error["detail"])
        self.assertEqual(await self.request("GET", "/api/game"), (200, game))

    async def test_victory_response_hides_defeated_unit_and_blocks_further_actions(self):
        self.game = GameState((
            Unit("blue-1", "blue", 1, 1),
            Unit("red-1", "red", 1, 2, health=1),
        ), conditions=Conditions(fog=True))
        status, game = await self.command(
            "POST", "/api/actions", {"action": "attack", "unit_id": "blue-1", "target_id": "red-1"},
        )
        self.assertEqual(status, 200, game)
        self.assertEqual(game["winner"], "blue")
        self.assertEqual([unit["unit_id"] for unit in game["units"]], ["blue-1"])
        self.assertTrue(game["victory_reason"])
        status, error = await self.command("POST", "/api/turns/end")
        self.assertEqual(status, 400)
        self.assertIn("game is over", error["detail"])
        self.assertEqual(await self.request("GET", "/api/game"), (200, game))

    async def test_mutations_require_match_id_and_revision(self):
        before = await self.request("GET", "/api/game")
        for method, path, payload in (
            ("POST", "/api/turns/end", None),
            ("POST", "/api/game/reset", None),
            ("POST", "/api/moves", {"unit_id": "blue-1", "row": 1, "column": 1}),
            ("POST", "/api/actions", {"action": "defend", "unit_id": "blue-1"}),
            ("PUT", "/api/conditions/fog", {"enabled": False}),
        ):
            with self.subTest(path=path):
                status, _ = await self.request(method, path, payload)
                self.assertEqual(status, 422)
        self.assertEqual(await self.request("GET", "/api/game"), before)

    async def test_old_match_command_cannot_mutate_new_match_at_same_revision(self):
        _, original = await self.request("GET", "/api/game")
        status, reset = await self.command("POST", "/api/game/reset")
        self.assertEqual(status, 200, reset)
        self.assertEqual((original["turn"], original["revision"]), (reset["turn"], reset["revision"]))
        self.assertNotEqual(original["match_id"], reset["match_id"])
        status, _ = await self.request(
            "POST", "/api/actions",
            {**self.match_version(original), "action": "defend", "unit_id": "blue-1"},
        )
        self.assertEqual(status, 409)
        self.assertEqual(await self.request("GET", "/api/game"), (200, reset))

    async def test_two_commands_from_same_revision_cannot_both_succeed(self):
        _, original = await self.request("GET", "/api/game")
        version = self.match_version(original)
        results = await asyncio.gather(*(
            self.request("POST", "/api/actions", {**version, "action": "defend", "unit_id": unit_id})
            for unit_id in ("blue-1", "blue-2")
        ))
        self.assertCountEqual([status for status, _ in results], [200, 409])
        updated = next(game for status, game in results if status == 200)
        self.assertEqual(updated["match_id"], original["match_id"])
        self.assertEqual(updated["revision"], original["revision"] + 1)
        self.assertEqual(updated["turn"], original["turn"])
        self.assertEqual(len(updated["acted_units"]), 1)
        self.assertEqual(await self.request("GET", "/api/game"), (200, updated))

    async def test_public_reset_rejects_a_client_supplied_seed(self):
        before = await self.request("GET", "/api/game")
        status, error = await self.command("POST", "/api/game/reset", {"seed": 8})
        self.assertEqual(status, 422)
        self.assertIn("seed", [item["loc"][-1] for item in error["detail"]])
        self.assertEqual(await self.request("GET", "/api/game"), before)

    async def test_reapplying_condition_does_not_increase_revision(self):
        _, original = await self.request("GET", "/api/game")
        status, unchanged = await self.command("PUT", "/api/conditions/fog", {"enabled": True})
        self.assertEqual((status, unchanged), (200, original))
