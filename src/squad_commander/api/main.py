from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from secrets import randbits
from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, StrictBool, StrictInt

from squad_commander.engine.actions import (
    attack_unit, defend_unit, heal_unit, scout_unit, visible_squares,
)
from squad_commander.engine.movement import move_unit
from squad_commander.engine.scenario import set_condition
from squad_commander.engine.state import BOARD_SIZE, MAX_HEALTH, Condition, GameState, initial_state
from squad_commander.engine.terrain import terrain_at
from squad_commander.engine.turns import end_turn


WEB_DIR = Path(__file__).resolve().parents[3] / "web"


class TurnRequest(BaseModel):
    expected_turn: StrictInt | None = None


class MoveRequest(TurnRequest):
    unit_id: str
    row: StrictInt
    column: StrictInt


class ActionRequest(TurnRequest):
    action: Literal["attack", "defend", "scout", "heal"]
    unit_id: str
    target_id: str | None = None


class ConditionRequest(TurnRequest):
    enabled: StrictBool


class ResetRequest(TurnRequest):
    seed: StrictInt | None = None


def game_payload(state: GameState) -> dict:
    visible = visible_squares(state)
    return {
        "board_size": BOARD_SIZE,
        "max_health": MAX_HEALTH,
        "turn": state.turn,
        "seed": state.seed,
        "active_squad": state.active_squad,
        "terrain": [
            [terrain_at(state.board, row, col, muddy=state.conditions.mud) for col in range(BOARD_SIZE)]
            for row in range(BOARD_SIZE)
        ],
        "visibility": [
            [(row, col) in visible for col in range(BOARD_SIZE)]
            for row in range(BOARD_SIZE)
        ],
        "units": [
            {
                **asdict(unit),
                "movement_points": unit.movement_points,
                "attack_damage": unit.attack_damage,
                "max_health": unit.max_health,
            }
            for unit in state.units
            if unit.health > 0 and (unit.row, unit.column) in visible
        ],
        "conditions": asdict(state.conditions),
        "acted_units": state.acted_units,
        "winner": state.winner,
        "victory_reason": state.victory_reason,
        "events": state.events,
        "agent_activity": [],
    }


def create_app(seed: int | None = None) -> FastAPI:
    app = FastAPI(title="Squad Commander")
    app.state.game = initial_state(randbits(32) if seed is None else seed)
    game_lock = Lock()

    def update_game(
        change: Callable[[GameState], GameState], expected_turn: int | None = None,
    ) -> dict:
        with game_lock:
            current = app.state.game
            if expected_turn is not None and expected_turn != current.turn:
                raise HTTPException(status_code=409, detail="The turn has changed. Reloaded the board.")
            try:
                updated = change(current)
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
            app.state.game = updated

        return game_payload(updated)

    @app.get("/")
    def index():
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/api/game")
    def get_game():
        return game_payload(app.state.game)

    @app.post("/api/moves")
    def post_move(move: MoveRequest):
        return update_game(
            lambda state: move_unit(state, move.unit_id, move.row, move.column),
            move.expected_turn,
        )

    @app.post("/api/actions")
    def post_action(command: ActionRequest):
        if command.action in ("attack", "heal"):
            if not command.target_id:
                raise HTTPException(status_code=400, detail="Choose a target.")
            action = attack_unit if command.action == "attack" else heal_unit
            return update_game(
                lambda state: action(state, command.unit_id, command.target_id),
                command.expected_turn,
            )
        action = defend_unit if command.action == "defend" else scout_unit
        return update_game(lambda state: action(state, command.unit_id), command.expected_turn)

    @app.post("/api/turns/end")
    def post_end_turn(request: TurnRequest | None = None):
        return update_game(end_turn, request.expected_turn if request else None)

    @app.put("/api/conditions/{condition}")
    def put_condition(condition: Condition, request: ConditionRequest):
        return update_game(
            lambda state: set_condition(state, condition, request.enabled),
            request.expected_turn,
        )

    @app.post("/api/game/reset")
    def reset_game(request: ResetRequest | None = None):
        seed = request.seed if request and request.seed is not None else randbits(32)
        return update_game(lambda state: initial_state(seed), request.expected_turn if request else None)

    return app


app = create_app()
