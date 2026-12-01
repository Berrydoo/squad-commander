from dataclasses import dataclass


BOARD_SIZE = 8


@dataclass(frozen=True)
class Unit:
    unit_id: str
    squad: str
    row: int
    column: int


@dataclass(frozen=True)
class GameState:
    units: tuple[Unit, ...]
    turn: int = 1


def initial_state() -> GameState:
    blue_units = tuple(
        Unit(f"blue-{row}", "blue", row, 0)
        for row in range(1, 7)
    )
    red_units = tuple(
        Unit(f"red-{row}", "red", row, BOARD_SIZE - 1)
        for row in range(1, 7)
    )
    return GameState(units=blue_units + red_units)