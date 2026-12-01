import json
import unittest
from dataclasses import replace

from squad_commander.api.main import create_app
from squad_commander.engine.state import GameState, Unit, UnitType
from tests.terrain_fixtures import board_with


class GameApiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.app = create_app(seed=8)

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
        self.assertEqual(board["seed"], 8)
        terrain = {tile for row in board["terrain"] for tile in row}
        self.assertEqual(terrain, {"land", "water", "mud", "hill", "forest"})
        self.assertEqual(board["agent_activity"], [])
        status, schema = await self.request("GET", "/openapi.json")
        self.assertEqual(status, 200)
        self.assertIn("/api/actions", schema["paths"])

    async def test_move_turn_stale_request_and_reset(self):
        self.app.state.game = GameState((Unit("blue-1", "blue", 1, 0),))
        status, moved = await self.request(
            "POST", "/api/moves", {"unit_id": "blue-1", "row": 1, "column": 1, "expected_turn": 1},
        )
        self.assertEqual(status, 200)
        self.assertEqual(moved["units"][0]["column"], 1)
        status, switched = await self.request("POST", "/api/turns/end", {"expected_turn": 1})
        self.assertEqual(status, 200)
        self.assertEqual((switched["turn"], switched["active_squad"]), (2, "red"))
        status, _ = await self.request("POST", "/api/turns/end", {"expected_turn": 1})
        self.assertEqual(status, 409)
        status, _ = await self.request(
            "POST", "/api/moves", {"unit_id": "blue-1", "row": 1, "column": 2, "expected_turn": 2},
        )
        self.assertEqual(status, 400)
        self.assertEqual(await self.request("GET", "/api/game"), (200, switched))
        status, cleared = await self.request("PUT", "/api/conditions/fog", {"enabled": False})
        self.assertEqual(status, 200)
        self.assertFalse(cleared["conditions"]["fog"])
        status, reset = await self.request("POST", "/api/game/reset", {"seed": 19})
        self.assertEqual(status, 200)
        self.assertEqual(reset["turn"], 1)
        self.assertTrue(reset["conditions"]["fog"])
        self.assertEqual({unit["column"] for unit in reset["units"]}, {0, 1})
        self.assertEqual(reset["seed"], 19)
        self.assertEqual(await self.request("POST", "/api/game/reset", {"seed": 19}), (200, reset))

    async def test_game_master_fog_and_scouting_hide_and_reveal_units(self):
        self.app.state.game = GameState((
            Unit("blue-3", "blue", 3, 2),
            Unit("red-3", "red", 3, 5),
        ))
        status, fog = await self.request("PUT", "/api/conditions/fog", {"enabled": True})
        self.assertEqual(status, 200)
        self.assertEqual([unit["unit_id"] for unit in fog["units"]], ["blue-3"])
        self.assertFalse(fog["visibility"][3][5])
        status, scout = await self.request("POST", "/api/actions", {"action": "scout", "unit_id": "blue-3"})
        self.assertEqual(status, 200)
        self.assertTrue(scout["visibility"][3][5])
        self.assertEqual(len(scout["units"]), 2)

    async def test_diagonal_move_and_attack_use_the_existing_endpoints(self):
        self.app.state.game = GameState((
            Unit("blue-1", "blue", 2, 2),
            Unit("blue-2", "blue", 0, 0),
            Unit("red-1", "red", 3, 3),
        ))
        status, moved = await self.request("POST", "/api/moves", {"unit_id": "blue-2", "row": 1, "column": 1})
        self.assertEqual(status, 200)
        self.assertEqual((moved["units"][1]["row"], moved["units"][1]["column"]), (1, 1))
        status, attacked = await self.request(
            "POST", "/api/actions", {"action": "attack", "unit_id": "blue-1", "target_id": "red-1"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(attacked["units"][2]["health"], 2)

    async def test_medic_heals_ally_through_action_endpoint(self):
        self.app.state.game = GameState((
            Unit("blue-6", "blue", 1, 1, unit_type=UnitType.MEDIC),
            Unit("blue-1", "blue", 2, 2, health=2),
        ))
        status, game = await self.request(
            "POST", "/api/actions", {"action": "heal", "unit_id": "blue-6", "target_id": "blue-1"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(game["units"][0]["unit_type"], "medic")
        self.assertEqual(game["units"][0]["movement_points"], 2)
        self.assertEqual(game["units"][1]["health"], 3)
        self.assertEqual(game["acted_units"], ["blue-6"])

    async def test_infantry_can_move_two_diagonal_steps_or_detour_around_mud(self):
        unit = Unit("blue-1", "blue", 2, 1)
        cases = (
            ("two diagonal steps past an ally", board_with(), (4, 3)),
            ("mud detour", board_with((2, 2, "mud"), (1, 2, "water")), (2, 3)),
        )
        for name, board, (row, column) in cases:
            with self.subTest(route=name):
                ally = Unit("blue-2", "blue", 3, 2)
                self.app.state.game = GameState((unit, ally), board=board)
                status, game = await self.request(
                    "POST", "/api/moves",
                    {"unit_id": unit.unit_id, "row": row, "column": column, "expected_turn": 1},
                )
                self.assertEqual(status, 200, game)
                self.assertEqual((game["units"][0]["row"], game["units"][0]["column"]), (row, column))
                self.assertEqual(game["acted_units"], [unit.unit_id])

    async def test_rejected_move_does_not_consume_action(self):
        self.app.state.game = replace(
            self.app.state.game,
            units=(Unit("blue-1", "blue", 1, 2), Unit("red-1", "red", 1, 7)),
            board=board_with((1, 3, "water")),
        )
        before = await self.request("GET", "/api/game")
        status, error = await self.request("POST", "/api/moves", {"unit_id": "blue-1", "row": 1, "column": 3})
        self.assertEqual(status, 400)
        self.assertIn("water", error["detail"])
        self.assertEqual(await self.request("GET", "/api/game"), before)
