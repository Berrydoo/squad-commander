from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from secrets import randbits
from threading import Lock
from typing import Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt

from squad_commander.engine.actions import (
    attack_unit, defend_unit, find_unit, heal_unit, legal_attacks, scout_unit, visible_squares,
)
from squad_commander.engine.movement import legal_moves, move_unit
from squad_commander.engine.scenario import set_condition
from squad_commander.engine.state import BOARD_SIZE, MAX_HEALTH, Condition, GameState, initial_state
from squad_commander.engine.terrain import terrain_at
from squad_commander.engine.turns import end_turn


WEB_DIR = Path(__file__).resolve().parents[3] / "web"


@dataclass(frozen=True)
class AttackImpact:
    revision: int
    row: int
    column: int
    blocked: bool


@dataclass(frozen=True)
class Match:
    match_id: UUID
    revision: int
    game: GameState
    attack_impact: AttackImpact | None = None


class MatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    match_id: UUID
    revision: StrictInt


class MoveRequest(MatchRequest):
    unit_id: str
    row: StrictInt
    column: StrictInt


class ActionRequest(MatchRequest):
    action: Literal["attack", "defend", "scout", "heal"]
    unit_id: str
    target_id: str | None = None


class ConditionRequest(MatchRequest):
    enabled: StrictBool


def game_payload(match: Match, *, viewer: Literal["blue", "red"] | None = None) -> dict:
    state = match.game
    visible = visible_squares(state, viewer=viewer)
    impact = match.attack_impact
    own_turn = viewer is None or viewer == state.active_squad
    return {
        "match_id": match.match_id,
        "revision": match.revision,
        "attack_impact": asdict(impact) if impact and (impact.row, impact.column) in visible else None,
        "board_size": BOARD_SIZE,
        "max_health": MAX_HEALTH,
        "turn": state.turn,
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
        "acted_units": state.acted_units if own_turn else (),
        "moved_only_units": state.moved_only_units if own_turn else (),
        "legal_attacks": legal_attacks(state, visible) if own_turn else [],
        "legal_moves": legal_moves(state, visible) if own_turn else {},
        "winner": state.winner,
        "victory_reason": state.victory_reason,
        "events": state.events if viewer is None else (),
        "agent_activity": [],
    }


def create_app(seed: int | None = None) -> FastAPI:
    app = FastAPI(title="Squad Commander")
    app.state.match = Match(uuid4(), 0, initial_state(randbits(128) if seed is None else seed))
    game_lock = Lock()

    def update_game(
        change: Callable[[GameState], GameState], request: MatchRequest, *, new_match: bool = False,
        attack_target_id: str | None = None,
    ) -> dict:
        with game_lock:
            current = app.state.match
            if request.match_id != current.match_id or request.revision != current.revision:
                raise HTTPException(status_code=409, detail="The game has changed. Reloaded the board.")
            try:
                updated = change(current.game)
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error

            if new_match:
                current = Match(uuid4(), 0, updated)
            elif updated is not current.game:
                revision = current.revision + 1
                impact = current.attack_impact
                if attack_target_id is not None:
                    before = find_unit(current.game, attack_target_id)
                    after = find_unit(updated, attack_target_id)
                    impact = AttackImpact(revision, after.row, after.column, before.health == after.health)
                current = replace(current, revision=revision, game=updated, attack_impact=impact)
            app.state.match = current

        return game_payload(current)

    @app.get("/")
    def index():
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/styles.css", include_in_schema=False)
    def stylesheet():
        return FileResponse(WEB_DIR / "styles.css", media_type="text/css")

    @app.get("/api/game")
    def get_game():
        return game_payload(app.state.match)

    @app.get("/api/game/views/{viewer}")
    def get_squad_view(viewer: Literal["blue", "red"]):
        return game_payload(app.state.match, viewer=viewer)

    @app.post("/api/moves")
    def post_move(move: MoveRequest):
        return update_game(
            lambda state: move_unit(state, move.unit_id, move.row, move.column),
            move,
        )

    @app.post("/api/actions")
    def post_action(command: ActionRequest):
        if command.action in ("attack", "heal"):
            if not command.target_id:
                raise HTTPException(status_code=400, detail="Choose a target.")
            action = attack_unit if command.action == "attack" else heal_unit
            return update_game(
                lambda state: action(state, command.unit_id, command.target_id),
                command,
                attack_target_id=command.target_id if command.action == "attack" else None,
            )
        action = defend_unit if command.action == "defend" else scout_unit
        return update_game(lambda state: action(state, command.unit_id), command)

    @app.post("/api/turns/end")
    def post_end_turn(request: MatchRequest):
        return update_game(end_turn, request)

    @app.put("/api/conditions/{condition}")
    def put_condition(condition: Condition, request: ConditionRequest):
        return update_game(
            lambda state: set_condition(state, condition, request.enabled),
            request,
        )

    @app.post("/api/game/reset")
    def reset_game(request: MatchRequest):
        return update_game(lambda _: initial_state(randbits(128)), request, new_match=True)

    return app


app = create_app()
