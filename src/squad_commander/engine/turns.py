from dataclasses import replace

from .actions import require_playable
from .state import GameState, record_event, starting_units


def reinforce(state: GameState) -> GameState:
    squad = state.active_squad
    if state.conditions.reinforcement_delay or squad in state.reinforced_squads:
        return state

    occupied = {(unit.row, unit.column) for unit in state.units if unit.health > 0}
    homes = {unit.unit_id: unit for unit in starting_units(state.seed, state.board)}
    for unit in state.units:
        if unit.squad != squad or unit.health != 0:
            continue
        home = homes.get(unit.unit_id)
        if home and (home.row, home.column) not in occupied:
            updated = replace(
                state,
                units=tuple(home if other is unit else other for other in state.units),
                reinforced_squads=(*state.reinforced_squads, squad),
            )
            return record_event(updated, f"{unit.unit_id} returned as a reinforcement.")
    return state


def end_turn(state: GameState) -> GameState:
    require_playable(state)
    next_squad = "red" if state.active_squad == "blue" else "blue"
    units = tuple(
        replace(
            unit,
            cover_spent=False,
            defending=unit.defending and unit.squad != next_squad,
            scouting=unit.scouting and unit.squad != next_squad,
        )
        if unit.cover_spent or (unit.squad == next_squad and (unit.defending or unit.scouting))
        else unit
        for unit in state.units
    )
    updated = replace(
        state, turn=state.turn + 1, active_squad=next_squad, units=units,
        acted_units=(), moved_only_units=(),
    )
    return reinforce(record_event(updated, f"Turn {updated.turn}. {next_squad.title()} to move."))
