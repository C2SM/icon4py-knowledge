from collections.abc import Collection, Mapping
from typing import Any

from model_proposed.common import field, states
from model_proposed.driver import driver_diagnostics, driver_output_sources


def output_variable_sources(
    *, tracer_config: states.TracerConfig, physics_outputs: Mapping[str, field.Field[Any, Any, Any]]
) -> dict[str, list[str]]:
    sources: dict[str, Collection[str]] = {
        "prognostic": driver_output_sources.PROGNOSTIC_VARIABLES,
        "diagnostic": driver_diagnostics.DIAGNOSTIC_VARIABLES,
        "tracer": driver_output_sources.tracer_variables(tracer_config),
        "physics": physics_outputs,
    }
    providers: dict[str, list[str]] = {}
    for source, names in sources.items():
        for name in names:
            providers.setdefault(name, []).append(source)
    return providers


def validate_output_variables(variables: Collection[str], sources: Mapping[str, Collection[str]]) -> None:
    if unknown := sorted(set(variables) - set(sources)):
        raise ValueError(f"Unknown output variables: {', '.join(unknown)}.")
    for name in variables:
        if len(sources[name]) > 1:
            raise ValueError(f"Output variable '{name}' is ambiguous: provided by {sources[name]}.")


# NOTE: temporary, replaced in parts 02 (collect), 05 (derived inputs) and 06 (io-config): goes,
# IO's `Input` is collected by quantity and its diagnostics are derived
class OutputStateAssembler:
    def __init__(
        self,
        *,
        variables: Collection[str],
        tracer_config: states.TracerConfig,
        physics_outputs: Mapping[str, field.Field[Any, Any, Any]],
    ) -> None:
        self._tracer_variables = driver_output_sources.tracer_variables(tracer_config)
        self._physics_outputs = physics_outputs
        sources = output_variable_sources(tracer_config=tracer_config, physics_outputs=physics_outputs)
        validate_output_variables(variables, sources)
        requested_diagnostics = [name for name in driver_diagnostics.DIAGNOSTIC_VARIABLES if name in variables]
        self._diagnostics_computer = (
            driver_diagnostics.DiagnosticsComputer(variables=requested_diagnostics) if requested_diagnostics else None
        )

    def assemble(
        self,
        variables: Collection[str],
        prognostic_state: states.PrognosticState,
        tracer_state: states.TracerState,
        diagnostic_state: states.Diagnostics,
    ) -> dict[str, field.Field[Any, Any, Any]]:
        requested = set(variables)
        state_: dict[str, field.Field[Any, Any, Any]] = {}
        prognostics = driver_output_sources.by_standard_name(prognostic_state)
        state_.update({name: f for name, f in prognostics.items() if name in requested})
        tracers = driver_output_sources.by_standard_name(tracer_state)
        state_.update({name: f for name, f in tracers.items() if name in requested})
        if diagnostic := [name for name in driver_diagnostics.DIAGNOSTIC_VARIABLES if name in requested]:
            assert self._diagnostics_computer is not None
            state_.update(self._diagnostics_computer.compute(prognostic_state, diagnostic_state, diagnostic))
        state_.update({name: f for name, f in self._physics_outputs.items() if name in requested})
        return state_
