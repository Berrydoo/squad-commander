from dataclasses import dataclass, replace
from enum import StrEnum
from random import Random


from .terrain import BOARD_SIZE, Board, PLAIN_BOARD, Square, generate_board
MAX_HEALTH = 3
_FULL_HEALTH = -1


class UnitType(StrEnum):
    INFANTRY = "infantry"
    SCOUT = "scout"
    MEDIC = "medic"
    HEAVY = "heavy"


class Condition(StrEnum):
    FOG = "fog"
    MUD = "mud"
    RADIO_INTERFERENCE = "radio_interference"
    REINFORCEMENT_DELAY = "reinforcement_delay"


@dataclass(frozen=True)
class Conditions:
    fog: bool = False
    mud: bool = False
    radio_interference: bool = False
    reinforcement_delay: bool = False


@dataclass(frozen=True)
class Unit:
    unit_id: str
    squad: str
    row: int
    column: int
    health: int = _FULL_HEALTH
    defending: bool = False
    scouting: bool = False
    cover_spent: bool = False
    unit_type: UnitType = UnitType.INFANTRY

    def __post_init__(self) -> None:
        if self.health == _FULL_HEALTH:
            object.__setattr__(self, "health", self.max_health)

    @property
    def max_health(self) -> int:
        return {UnitType.SCOUT: 2, UnitType.HEAVY: 4}.get(self.unit_type, MAX_HEALTH)

    @property
    def movement_points(self) -> int:
        return {UnitType.HEAVY: 1, UnitType.SCOUT: 3}.get(self.unit_type, 2)

    @property
    def attack_damage(self) -> int:
        return 2 if self.unit_type == UnitType.HEAVY else 1


@dataclass(frozen=True)
class GameState:
    units: tuple[Unit, ...]
    turn: int = 1
    active_squad: str = "blue"
    conditions: Conditions = Conditions()
    acted_units: tuple[str, ...] = ()
    reinforced_squads: tuple[str, ...] = ()
    winner: str | None = None
    victory_reason: str | None = None
    events: tuple[str, ...] = ()
    board: Board = PLAIN_BOARD
    seed: int | None = None
    moved_only_units: tuple[str, ...] = ()


def deployment_squares(
    rng: Random, board: Board, edge: int, inner: int, count: int,
) -> list[Square]:
    edge_squares = [(row, edge) for row in range(BOARD_SIZE) if board[row][edge] != "water"]
    inner_squares = [(row, inner) for row in range(BOARD_SIZE) if board[row][inner] != "water"]
    if not edge_squares or not inner_squares:
        return rng.sample(edge_squares + inner_squares, count)
    # Use both home columns, then shuffle so no role is tied to either column.
    squares = [rng.choice(edge_squares), rng.choice(inner_squares)]
    remaining = [square for square in edge_squares + inner_squares if square not in squares]
    squares.extend(rng.sample(remaining, count - len(squares)))
    rng.shuffle(squares)
    return squares


def starting_units(seed: int | None = None, board: Board = PLAIN_BOARD) -> tuple[Unit, ...]:
    roles = (
        UnitType.INFANTRY, UnitType.INFANTRY, UnitType.INFANTRY,
        UnitType.HEAVY, UnitType.SCOUT, UnitType.MEDIC,
    )
    rng = Random(seed) if seed is not None else None
    units = []
    for squad, edge, inner in (("blue", 0, 1), ("red", BOARD_SIZE - 1, BOARD_SIZE - 2)):
        squares = (
            deployment_squares(rng, board, edge, inner, len(roles))
            if rng is not None
            else [(row, edge) for row in range(1, len(roles) + 1)]
        )
        for number, (role, (row, column)) in enumerate(zip(roles, squares, strict=True), start=1):
            units.append(Unit(f"{squad}-{number}", squad, row, column, unit_type=role))
    return tuple(units)


def initial_state(seed: int = 0) -> GameState:
    board = generate_board(seed)
    return GameState(
        units=starting_units(seed, board),
        conditions=Conditions(fog=True),
        board=board,
        seed=seed,
    )


def record_event(state: GameState, message: str) -> GameState:
    return replace(state, events=(*state.events[-29:], message))
