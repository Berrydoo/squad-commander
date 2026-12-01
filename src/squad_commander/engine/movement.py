from dataclasses import replace

from .actions import finish_action, square_distance, unit_for_action
from .state import BOARD_SIZE, GameState
from .terrain import Board, Square, neighbors, terrain_at


def can_cross(board: Board, square: Square, enemy_squares: set[Square]) -> bool:
    return square not in enemy_squares and terrain_at(board, *square) != "water"


def is_blocked_corner(board: Board, start: Square, end: Square, enemy_squares: set[Square]) -> bool:
    row, column = start
    next_row, next_column = end
    if row == next_row or column == next_column:
        return False
    return not (
        can_cross(board, (row, next_column), enemy_squares)
        or can_cross(board, (next_row, column), enemy_squares)
    )


def reachable_squares(
    state: GameState, start: Square, enemy_squares: set[Square], movement_points: int,
) -> set[Square]:
    remaining = {start: movement_points}
    frontier = [start]
    while frontier:
        square = frontier.pop()
        for destination in neighbors(*square, diagonal=True):
            if not can_cross(state.board, destination, enemy_squares):
                continue
            if is_blocked_corner(state.board, square, destination, enemy_squares):
                continue
            terrain = terrain_at(state.board, *destination, muddy=state.conditions.mud)
            points = remaining[square] - (movement_points if terrain == "mud" else 1)
            if points > remaining.get(destination, -1):
                remaining[destination] = points
                if points:
                    frontier.append(destination)
    return remaining.keys() - {start}


def move_unit(state: GameState, unit_id: str, new_row: int, new_column: int) -> GameState:
    unit = unit_for_action(state, unit_id)
    if not (0 <= new_row < BOARD_SIZE and 0 <= new_column < BOARD_SIZE):
        raise ValueError(f"New position ({new_row}, {new_column}) is out of bounds.")

    destination = new_row, new_column
    distance = square_distance(unit, *destination)
    movement_points = unit.movement_points
    if not 1 <= distance <= movement_points:
        limit = "1 square" if movement_points == 1 else f"{movement_points} squares"
        raise ValueError(f"Invalid move for unit {unit_id}. This unit can move up to {limit}.")

    terrain = terrain_at(state.board, *destination, muddy=state.conditions.mud)
    if terrain == "water":
        raise ValueError(f"Invalid move for unit {unit_id}. Units cannot move into water.")

    occupied = {
        (other.row, other.column): other.squad
        for other in state.units
        if other is not unit and other.health > 0
    }
    if destination in occupied:
        raise ValueError(f"New position {destination} is already occupied by another unit.")
    if terrain == "mud" and distance > 1:
        raise ValueError("Entering mud uses the full movement allowance. Choose an adjacent mud square.")
    enemy_squares = {square for square, squad in occupied.items() if squad != unit.squad}
    if destination not in reachable_squares(state, (unit.row, unit.column), enemy_squares, movement_points):
        raise ValueError("No open route within this unit’s movement allowance.")

    moved = replace(unit, row=new_row, column=new_column, cover_spent=False)
    return finish_action(state, unit, f"{unit_id} moved.", moved)
