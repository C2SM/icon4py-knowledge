import datetime

import icon4py.model.common.utils as common_utils

from model_proposed.atmosphere.diffusion import diffusion
from model_proposed.atmosphere.dycore import solve_nonhydro as solve_nh
from model_proposed.atmosphere.subgrid_scale_physics.physics_driver import physics_driver
from model_proposed.atmosphere.tracer_advection import tracer_advection
from model_proposed.common import state, states
from model_proposed.common.io import io as common_io
from model_proposed.driver import driver_io, driver_states, driver_utils
import config
import ops


class Icon4pyDriver:
    def __init__(
        self,
        *,
        granules: driver_utils.Granules,
        model_time_variables: driver_states.ModelTimeVariables,
        io_monitor: common_io.IOMonitor,
        output_assembler: driver_io.OutputStateAssembler,
    ) -> None:
        self.io_monitor = io_monitor
        self._output_assembler = output_assembler
        self.granules = granules
        self.model_time_variables = model_time_variables

    def _is_last_substep(self, step_nr: int) -> bool:
        return step_nr == (self.model_time_variables.ndyn_substeps_var - 1)

    @staticmethod
    def _is_first_substep(step_nr: int) -> bool:
        return step_nr == 0

    def _store_output(
        self,
        prognostic_state: states.PrognosticState,
        tracer_state: states.TracerState,
        diagnostic_state: states.Diagnostics,
        simulation_current_datetime: datetime.datetime,
    ) -> None:
        # NOTE: temporary, replaced in parts 02 (collect) and 06 (io-config):
        # `self.io_monitor.run(collect(self.io_monitor.Input, ...))`
        variables = self.io_monitor.variables_at_capture_time()
        state_to_store = (
            self._output_assembler.assemble(variables, prognostic_state, tracer_state, diagnostic_state)
            if variables
            else {}
        )
        self.io_monitor.store(state_to_store, simulation_current_datetime)

    def time_integration(self, ds: driver_states.DriverStates) -> None:
        self._store_output(
            ds.prognostics.current, ds.tracers.current, ds.diagnostic, self.model_time_variables.simulation_current_datetime
        )
        for time_step in range(self.model_time_variables.n_time_steps):
            self.model_time_variables.advance_simulation_datetime()
            self._integrate_one_time_step(ds)
            self._store_output(
                ds.prognostics.current,
                ds.tracers.current,
                ds.diagnostic,
                self.model_time_variables.simulation_current_datetime,
            )

    def _integrate_one_time_step(self, ds: driver_states.DriverStates) -> None:
        prognostic_states, tracers = ds.prognostics, ds.tracers
        self._do_dyn_substepping(ds.dycore_diagnostics, prognostic_states, ds.prep_advection_prognostic)
        dtime = self.model_time_variables.dtime_in_seconds
        # diffusion and the physics work in place: both views are over the same states
        self.granules.diffusion.run(
            state.collect(diffusion.Diffusion.Input, prognostic_states.next, dtime=dtime),
            state.collect(diffusion.Diffusion.Output, prognostic_states.next),
        )
        self.granules.tracer_advection.run(
            state.collect(
                tracer_advection.Advection.Input, tracers.current, ds.prep_advection_prognostic, dtime=dtime
            ),
            state.collect(tracer_advection.Advection.Output, tracers.next),
        )
        if self.granules.physics is not None:
            self.granules.physics.run(
                state.collect(
                    physics_driver.PhysicsDriver.Input,
                    prognostic_states.next,
                    tracers.next,
                    simulation_current_datetime=self.model_time_variables.simulation_current_datetime,
                ),
                state.collect(physics_driver.PhysicsDriver.Output, prognostic_states.next, tracers.next, ds.diagnostic),
            )
        prognostic_states.swap()
        tracers.swap()

    def _update_time_levels_for_velocity_tendencies(
        self, dycore_diagnostics: states.DycoreDiagnostics, at_first_substep: bool
    ) -> None:
        if not at_first_substep:
            dycore_diagnostics.normal_wind_advective_tendency.swap()

    def _do_dyn_substepping(
        self,
        dycore_diagnostics: states.DycoreDiagnostics,
        prognostic_states: common_utils.TimeStepPair[states.PrognosticState],
        prep_adv: states.PrepAdvection,
    ) -> None:
        for dyn_substep in range(self.model_time_variables.ndyn_substeps_var):
            self._update_time_levels_for_velocity_tendencies(
                dycore_diagnostics, at_first_substep=self._is_first_substep(dyn_substep)
            )
            pair = dycore_diagnostics.normal_wind_advective_tendency
            self.granules.solve_nonhydro.run(
                state.collect(
                    solve_nh.SolveNonhydro.Input,
                    prognostic_states.current,
                    dtime=self.model_time_variables.substep_timestep,
                    ndyn_substeps_var=self.model_time_variables.ndyn_substeps_var,
                    at_first_substep=self._is_first_substep(dyn_substep),
                    at_last_substep=self._is_last_substep(dyn_substep),
                ),
                # the two members of the pair are one quantity, so they are given by keyword
                output=state.collect(
                    solve_nh.SolveNonhydro.Output,
                    prognostic_states.next,
                    prep_adv,
                    dycore_diagnostics,
                    normal_wind_advective_tendency_predictor=pair.predictor,
                    normal_wind_advective_tendency_corrector=pair.corrector,
                ),
            )
            if not self._is_last_substep(dyn_substep):
                prognostic_states.swap()


def _initial(name: str, dims: tuple[object, ...]) -> ops.Array:
    return ops.initial(name, tuple(ops.SIZES[d] for d in dims))  # type: ignore[index]  # dims are gtx.Dimension


def initial_states(tracer_config: states.TracerConfig) -> driver_states.DriverStates:
    prognostic_now = state.allocate(states.PrognosticState, ops.SIZES, fill=_initial)
    prognostic_next = state.copy(prognostic_now, state.allocate(states.PrognosticState, ops.SIZES))
    active = tracer_config.active_names
    tracer_now = state.allocate(states.TracerState, ops.SIZES, fill=_initial, only=active)
    tracer_next = state.copy(tracer_now, state.allocate(states.TracerState, ops.SIZES, only=active))
    return driver_states.DriverStates(
        prep_advection_prognostic=state.allocate(states.PrepAdvection, ops.SIZES),
        dycore_diagnostics=state.allocate(states.DycoreDiagnostics, ops.SIZES),
        diagnostic=state.allocate(states.Diagnostics, ops.SIZES),
        prognostics=common_utils.TimeStepPair(prognostic_now, prognostic_next),
        tracers=common_utils.TimeStepPair(tracer_now, tracer_next),
    )


def initialize_driver(run_config: config.Config) -> Icon4pyDriver:
    model_time_variables = driver_states.ModelTimeVariables(
        start=ops.START, n_time_steps=ops.N_STEPS, dtime=ops.DTIME, ndyn_substeps=ops.NDYN_SUBSTEPS
    )
    granules = driver_utils.initialize_granules(model_time_variables, run_config.physics)
    variables = list(run_config.output_variables)
    output_assembler = driver_io.OutputStateAssembler(
        variables=variables,
        tracer_config=states.TracerConfig.from_ntracer(run_config.ntracer),
        physics_outputs=granules.physics.diagnostic_fields() if granules.physics is not None else {},
    )
    return Icon4pyDriver(
        granules=granules,
        model_time_variables=model_time_variables,
        io_monitor=common_io.IOMonitor(variables=variables),
        output_assembler=output_assembler,
    )


def run_driver(run_config: config.Config) -> tuple[driver_states.DriverStates, Icon4pyDriver]:
    icon4py_driver = initialize_driver(run_config)
    ds = initial_states(states.TracerConfig.from_ntracer(run_config.ntracer))
    icon4py_driver.time_integration(ds)
    return ds, icon4py_driver
