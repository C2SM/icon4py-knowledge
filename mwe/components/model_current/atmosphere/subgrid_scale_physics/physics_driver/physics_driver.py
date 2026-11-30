import dataclasses
import datetime
from typing import Any, Protocol

from model_current.atmosphere.subgrid_scale_physics.physics_driver import physics_state
from model_current.atmosphere.subgrid_scale_physics.physics_driver.process_time_control import ProcessTimeControl
from model_current.common.components.component_state import ComponentState
from model_current.common.components.components import Component
from model_current.common.states import diagnostic_state, prognostic_state, tracer_states


class PhysicsComponent(Component[Any, Any], Protocol):
    def bind_output_buffers(self, buffers: dict[str, Any]) -> None: ...


@dataclasses.dataclass
class PhysicsProcess:
    name: str
    component: PhysicsComponent
    state: ComponentState
    time_control: ProcessTimeControl
    _cached_output: dict[str, Any] | None = dataclasses.field(default=None, init=False, repr=False)

    def run(
        self, state: physics_state.PhysicsState, step_start_datetime: datetime.datetime, dtime: datetime.timedelta
    ) -> dict[str, Any]:
        tc = self.time_control
        tc.validate_interval(dtime)
        if not tc.is_in_window(step_start_datetime):
            return {}
        if tc.is_active(step_start_datetime) or self._cached_output is None:
            self._cached_output = self.component(self.state.as_component_input(state), step_start_datetime)
        return self._cached_output


class PhysicsDriver:
    def __init__(
        self,
        processes: list[PhysicsProcess],
        state: physics_state.PhysicsState,
        tendencies: physics_state.Tendencies,
    ) -> None:
        self._processes = processes
        self._state = state
        self._tendencies = tendencies
        for process in processes:
            process.component.bind_output_buffers(
                state.allocate_process_diagnostics(process.name, process.component.outputs_properties)
            )

    def diagnostic_outputs(self) -> list[physics_state.DiagnosticOutput]:
        return list(self._state.diagnostic_outputs())

    def run(
        self,
        *,
        prognostic: prognostic_state.PrognosticState,
        tracers: tracer_states.TracerState,
        diagnostics: diagnostic_state.DiagnosticState,
        dtime: datetime.timedelta,
        simulation_current_datetime: datetime.datetime,
    ) -> None:
        step_start_datetime = simulation_current_datetime - dtime
        self._state.compute_diagnostics(prognostic, tracers, diagnostics)
        self._tendencies.zero()
        dt_seconds = dtime.total_seconds()
        for process in self._processes:
            outputs = process.run(self._state, step_start_datetime, dtime)
            outputs_properties = process.component.outputs_properties
            self._tendencies.accumulate(outputs, outputs_properties)
            self._state.update(outputs, outputs_properties, dt_seconds)
        self._state.update_prognostics(self._tendencies.sums, dt_seconds)
