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
    sides = ((row, next_column), (next_row, column))
    return any(side in enemy_squares for side in sides) and not any(
        can_cross(board, side, enemy_squares) for side in sides
    )


def reachable_squares(
    state: GameState, start: Square, enemy_squares: set[Square], movement_points: int,
) -> set[Square]:
    mud_cost = min(2, movement_points)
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
            points = remaining[square] - (mud_cost if terrain == "mud" else 1)
            if points > remaining.get(destination, -1):
                remaining[destination] = points
                if points:
                    frontier.append(destination)
    return remaining.keys() - {start}


def occupied_squares(state: GameState) -> dict[Square, str]:
    return {(unit.row, unit.column): unit.squad for unit in state.units if unit.health > 0}


def legal_moves(state: GameState, visible: frozenset[Square]) -> dict[str, list[Square]]:
    if state.winner:
        return {}

    occupied = occupied_squares(state)
    blocked = {square for square, squad in occupied.items() if squad != state.active_squad}
    # Treat unseen squares as possible enemy blockers, including at diagonal corners.
    blocked.update(
        (row, column)
        for row in range(BOARD_SIZE)
        for column in range(BOARD_SIZE)
        if (row, column) not in visible
    )
    moves = {}
    for candidate in state.units:
        if candidate.squad != state.active_squad:
            continue
        try:
            unit = unit_for_action(state, candidate.unit_id)
        except ValueError:
            continue
        reachable = reachable_squares(state, (unit.row, unit.column), blocked, unit.movement_points)
        destinations = sorted(reachable - occupied.keys())
        if destinations:
            moves[unit.unit_id] = destinations
    return moves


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

    occupied = occupied_squares(state)
    if destination in occupied:
        raise ValueError(f"New position {destination} is already occupied by another unit.")
    enemy_squares = {square for square, squad in occupied.items() if squad != unit.squad}
    if destination not in reachable_squares(state, (unit.row, unit.column), enemy_squares, movement_points):
        raise ValueError("No open route within this unit’s movement allowance.")

    moved = replace(unit, row=new_row, column=new_column, cover_spent=False)
    return finish_action(state, unit, f"{unit_id} moved.", moved, moved=True)
