from collections.abc import Collection, Iterable
from typing import Final

from model_current.atmosphere.subgrid_scale_physics.physics_driver import physics_state
from model_current.common.states import data as state_data, prognostic_state as prognostics, tracer_states
import ops

PROGNOSTIC_VARIABLES: Final[list[str]] = [
    "air_density",
    "exner_function",
    "virtual_potential_temperature",
    "upward_air_velocity",
    "normal_velocity",
]


def prognostic_state_to_fields(
    prognostic_state: prognostics.PrognosticState, variables: Collection[str]
) -> dict[str, ops.Field]:
    state: dict[str, ops.Field] = {}
    for name in variables:
        metadata = state_data.PROGNOSTIC_CF_ATTRIBUTES[name]
        assert metadata.icon_var_name is not None
        state[name] = getattr(prognostic_state, metadata.icon_var_name)
    return state


def tracer_state_to_fields(tracer_state: tracer_states.TracerState, variables: Collection[str]) -> dict[str, ops.Field]:
    active = {tracer.name: tracer.field for tracer in tracer_state.active_fields()}
    return {name: active[name] for name in variables}


def physics_diagnostic_outputs(
    outputs: Iterable[physics_state.DiagnosticOutput] | None,
) -> dict[str, physics_state.DiagnosticOutput]:
    return {output.metadata.standard_name: output for output in outputs or ()}
