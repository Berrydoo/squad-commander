from dataclasses import replace

from .state import BOARD_SIZE, GameState, Unit, UnitType, record_event
from .terrain import COVER_TERRAIN, Square, terrain_at


def require_playable(state: GameState) -> None:
    if state.winner:
        raise ValueError("The game is over. Reset it to play again.")


def find_unit(state: GameState, unit_id: str) -> Unit:
    for unit in state.units:
        if unit.unit_id == unit_id:
            return unit
    raise ValueError(f"Unit with ID {unit_id} not found in the current state.")


def unit_for_action(state: GameState, unit_id: str, *, attack: bool = False) -> Unit:
    require_playable(state)
    unit = find_unit(state, unit_id)
    if unit.squad != state.active_squad:
        raise ValueError(f"It is {state.active_squad.title()}'s turn.")
    if unit.health == 0:
        raise ValueError(f"{unit_id} is out of play.")
    if unit_id in state.acted_units and not (attack and unit_id in state.moved_only_units):
        raise ValueError(f"{unit_id} has already acted this turn.")
    return unit


def square_distance(unit: Unit, row: int, column: int) -> int:
    return max(abs(unit.row - row), abs(unit.column - column))


def finish_action(
    state: GameState, actor: Unit, message: str, *updated_units: Unit, moved: bool = False,
) -> GameState:
    updates = {unit.unit_id: unit for unit in updated_units}
    acted_units = state.acted_units
    if actor.unit_id not in acted_units:
        acted_units = (*acted_units, actor.unit_id)
    moved_only_units = state.moved_only_units
    if moved:
        moved_only_units = (*moved_only_units, actor.unit_id)
    elif actor.unit_id in moved_only_units:
        moved_only_units = tuple(unit_id for unit_id in moved_only_units if unit_id != actor.unit_id)
    updated = replace(
        state,
        units=tuple(updates.get(unit.unit_id, unit) for unit in state.units),
        acted_units=acted_units,
        moved_only_units=moved_only_units,
    )
    return record_event(updated, message)


def attack_target_error(actor: Unit, target: Unit) -> str | None:
    if target.squad == actor.squad or target.health == 0:
        return "Choose an opposing unit still in play."
    if square_distance(actor, target.row, target.column) != 1:
        return "An attack requires an adjacent opposing unit."
    return None


def legal_attacks(state: GameState, visible: frozenset[Square]) -> list[dict[str, str]]:
    if state.winner:
        return []

    attacks = []
    visible_enemies = [
        unit for unit in state.units
        if unit.squad != state.active_squad and (unit.row, unit.column) in visible
    ]
    for unit in state.units:
        if unit.squad != state.active_squad:
            continue
        try:
            actor = unit_for_action(state, unit.unit_id, attack=True)
        except ValueError:
            continue
        for target in visible_enemies:
            if attack_target_error(actor, target) is None:
                attacks.append({"unit_id": actor.unit_id, "target_id": target.unit_id})

    return attacks


def attack_unit(state: GameState, unit_id: str, target_id: str) -> GameState:
    actor = unit_for_action(state, unit_id, attack=True)
    target = find_unit(state, target_id)
    error = attack_target_error(actor, target)
    if error:
        raise ValueError(error)

    terrain = terrain_at(state.board, target.row, target.column)
    has_cover = terrain in COVER_TERRAIN and not target.cover_spent
    updated_target = target
    protection = None
    if target.defending:
        updated_target = replace(target, defending=False)
        protection = "fortification"
    elif has_cover:
        updated_target = replace(target, cover_spent=True)
        protection = f"{terrain} cover"

    damage = actor.attack_damage - (1 if protection else 0)
    messages = []
    if protection:
        messages.append(f"{target_id}'s {protection} absorbed 1 damage.")
    if damage:
        updated_target = replace(updated_target, health=max(0, target.health - damage))
        messages.append(hit_message(unit_id, updated_target))
    message = " ".join(messages)
    updated = finish_action(state, actor, message, updated_target)
    if any(unit.squad == target.squad and unit.health > 0 for unit in updated.units):
        return updated
    return replace(updated, winner=actor.squad, victory_reason="Opposing squad eliminated")


def hit_message(attacker: str, target: Unit) -> str:
    if target.health == 0:
        return f"{attacker} took {target.unit_id} out of play."
    return f"{attacker} hit {target.unit_id}. {target.health} health remains."


def heal_unit(state: GameState, unit_id: str, target_id: str) -> GameState:
    medic = unit_for_action(state, unit_id)
    if medic.unit_type != UnitType.MEDIC:
        raise ValueError("Only medics can heal.")
    target = find_unit(state, target_id)
    if target.squad != medic.squad or target.health == 0:
        raise ValueError("Choose an ally still in play.")
    if target_id != unit_id and square_distance(medic, target.row, target.column) != 1:
        raise ValueError("A medic can heal itself or an adjacent ally.")
    if target.health >= target.max_health:
        raise ValueError(f"{target_id} is already at full health.")

    healed = replace(target, health=target.health + 1)
    return finish_action(state, medic, f"{unit_id} healed {target_id} for 1 health.", healed)


def defend_unit(state: GameState, unit_id: str) -> GameState:
    unit = unit_for_action(state, unit_id)
    return finish_action(state, unit, f"{unit_id} is defending.", replace(unit, defending=True))


def scout_unit(state: GameState, unit_id: str) -> GameState:
    unit = unit_for_action(state, unit_id)
    if unit.unit_type == UnitType.SCOUT:
        raise ValueError("Scout units already have three-square vision.")
    if state.conditions.radio_interference:
        raise ValueError("Radio interference prevents scouting reports.")
    return finish_action(state, unit, f"{unit_id} scouted.", replace(unit, scouting=True))


def visible_squares(
    state: GameState, *, viewer: str | None = None
) -> frozenset[tuple[int, int]]:
    viewer = state.active_squad if viewer is None else viewer
    if not state.conditions.fog:
        return frozenset((row, col) for row in range(BOARD_SIZE) for col in range(BOARD_SIZE))
    visible = set()
    for unit in state.units:
        if unit.squad != viewer or unit.health <= 0:
            continue
        radius = sight_range(state, unit)
        visible.update(
            (row, col)
            for row in range(BOARD_SIZE)
            for col in range(BOARD_SIZE)
            if square_distance(unit, row, col) <= radius
        )
    return frozenset(visible)


def sight_range(state: GameState, unit: Unit) -> int:
    if unit.unit_type == UnitType.SCOUT:
        return 3
    if unit.scouting and not state.conditions.radio_interference:
        return 3
    return 2 if terrain_at(state.board, unit.row, unit.column) == "hill" else 1
