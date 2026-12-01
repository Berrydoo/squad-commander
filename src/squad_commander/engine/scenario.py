from dataclasses import replace

from .actions import require_playable
from .state import Condition, GameState, record_event


def set_condition(state: GameState, condition: Condition, enabled: bool) -> GameState:
    require_playable(state)
    condition = Condition(condition)
    if getattr(state.conditions, condition.value) == enabled:
        return state

    updated = replace(state, conditions=replace(state.conditions, **{condition.value: enabled}))

    label = condition.value.replace("_", " ").capitalize()
    change = "enabled" if enabled else "cleared"
    return record_event(updated, f"{label} {change}.")
