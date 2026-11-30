from collections.abc import Collection, Iterable, Mapping

from model_current.atmosphere.subgrid_scale_physics.physics_driver import physics_state
from model_current.common.states import (
    diagnostic_state as diagnostics,
    prognostic_state as prognostics,
    tracer_states,
)
from model_current.driver import driver_diagnostics, driver_output_sources
import ops


def output_variable_sources(
    *,
    tracer_config: tracer_states.TracerConfig,
    physics_outputs: Mapping[str, physics_state.DiagnosticOutput],
) -> dict[str, list[str]]:
    sources: dict[str, Collection[str]] = {
        "prognostic": driver_output_sources.PROGNOSTIC_VARIABLES,
        "diagnostic": driver_diagnostics.DIAGNOSTIC_VARIABLES,
        "tracer": tracer_config.active_names,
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


class OutputStateAssembler:
    def __init__(
        self,
        *,
        variables: Collection[str],
        tracer_config: tracer_states.TracerConfig,
        physics_diagnostics: Iterable[physics_state.DiagnosticOutput] | None,
    ) -> None:
        self._tracer_names = tracer_config.active_names
        self._physics_outputs = driver_output_sources.physics_diagnostic_outputs(physics_diagnostics)
        sources = output_variable_sources(tracer_config=tracer_config, physics_outputs=self._physics_outputs)
        validate_output_variables(variables, sources)
        requested_diagnostics = [name for name in driver_diagnostics.DIAGNOSTIC_VARIABLES if name in variables]
        self._diagnostics_computer = (
            driver_diagnostics.DiagnosticsComputer(variables=requested_diagnostics) if requested_diagnostics else None
        )

    def assemble(
        self,
        variables: Collection[str],
        prognostic_state: prognostics.PrognosticState,
        tracer_state: tracer_states.TracerState,
        diagnostic_state: diagnostics.DiagnosticState,
    ) -> dict[str, ops.Field]:
        requested = set(variables)
        state: dict[str, ops.Field] = {}
        if prognostic := [name for name in driver_output_sources.PROGNOSTIC_VARIABLES if name in requested]:
            state.update(driver_output_sources.prognostic_state_to_fields(prognostic_state, prognostic))
        if tracers := [name for name in self._tracer_names if name in requested]:
            state.update(driver_output_sources.tracer_state_to_fields(tracer_state, tracers))
        if diagnostic := [name for name in driver_diagnostics.DIAGNOSTIC_VARIABLES if name in requested]:
            assert self._diagnostics_computer is not None
            state.update(self._diagnostics_computer.compute(prognostic_state, diagnostic_state, diagnostic))
        if physics := [name for name in self._physics_outputs if name in requested]:
            state.update({name: self._physics_outputs[name].field for name in physics})
        return state
