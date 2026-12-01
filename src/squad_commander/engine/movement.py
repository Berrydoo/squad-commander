from dataclasses import replace

from .state import BOARD_SIZE, GameState

def move_unit(state: GameState, unit_id: str, new_row: int, new_column: int) -> GameState:
    unit = next((u for u in state.units if u.unit_id == unit_id), None)
    if unit is None:
        raise ValueError(f"Unit with ID {unit_id} not found in the current state.")
    if not (0 <= new_row < BOARD_SIZE) or not (0 <= new_column < BOARD_SIZE):
        raise ValueError(f"New position ({new_row}, {new_column}) is out of bounds.")

    distance = abs(unit.row - new_row) + abs(unit.column - new_column)
    if distance != 1:
        raise ValueError(f"Invalid move for unit {unit_id}. Units can only move one square at a time.") 

    if any(u.row == new_row and u.column == new_column for u in state.units):
        raise ValueError(f"New position ({new_row}, {new_column}) is already occupied by another unit.")

    moved_unit = replace(unit, row=new_row, column=new_column)
    new_units = tuple(moved_unit if other is unit else other for other in state.units)
    return replace(state, units=new_units)
