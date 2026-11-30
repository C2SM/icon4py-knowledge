import datetime

import icon4py.model.common.utils as common_utils
from icon4py.model.common import type_alias as ta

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
        self.granules.diffusion.run(
            *self._diffusion_views(prognostic_states.next, self.model_time_variables.dtime_in_seconds)
        )
        self.granules.tracer_advection.run(*self._advection_views(tracers, ds.prep_advection_prognostic))
        if self.granules.physics is not None:
            self.granules.physics.run(*self._physics_views(prognostic_states.next, tracers.next, ds.diagnostic))
        prognostic_states.swap()
        tracers.swap()

    def _update_time_levels_for_velocity_tendencies(
        self, dycore_diagnostics: states.DycoreDiagnostics, at_first_substep: bool
    ) -> None:
        if not at_first_substep:
            dycore_diagnostics.normal_wind_advective_tendency.swap()

    # NOTE: temporary, replaced in part 02 (collect): the view is collected by quantity
    # instead of spelled out by keyword.
    def _dycore_input(
        self, prognostics_now: states.PrognosticState, *, at_first_substep: bool, at_last_substep: bool
    ) -> solve_nh.SolveNonhydro.Input:
        return solve_nh.SolveNonhydro.Input(
            rho=prognostics_now.rho,
            w=prognostics_now.w,
            vn=prognostics_now.vn,
            exner=prognostics_now.exner,
            theta_v=prognostics_now.theta_v,
            dtime=self.model_time_variables.substep_timestep,
            ndyn_substeps_var=self.model_time_variables.ndyn_substeps_var,
            at_first_substep=at_first_substep,
            at_last_substep=at_last_substep,
        )

    # NOTE: temporary, replaced in part 02 (collect): the view is collected by quantity
    # instead of spelled out by keyword.
    def _dycore_output(
        self,
        prognostics_next: states.PrognosticState,
        prep_adv: states.PrepAdvection,
        dycore_diagnostics: states.DycoreDiagnostics,
    ) -> solve_nh.SolveNonhydro.Output:
        return solve_nh.SolveNonhydro.Output(
            rho=prognostics_next.rho,
            w=prognostics_next.w,
            vn=prognostics_next.vn,
            exner=prognostics_next.exner,
            theta_v=prognostics_next.theta_v,
            vn_traj=prep_adv.vn_traj,
            mass_flx_me=prep_adv.mass_flx_me,
            normal_wind_advective_tendency_predictor=dycore_diagnostics.normal_wind_advective_tendency.predictor,
            normal_wind_advective_tendency_corrector=dycore_diagnostics.normal_wind_advective_tendency.corrector,
            theta_v_at_cells_on_half_levels=dycore_diagnostics.theta_v_at_cells_on_half_levels,
        )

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
            self.granules.solve_nonhydro.run(
                self._dycore_input(
                    prognostic_states.current,
                    at_first_substep=self._is_first_substep(dyn_substep),
                    at_last_substep=self._is_last_substep(dyn_substep),
                ),
                output=self._dycore_output(prognostic_states.next, prep_adv, dycore_diagnostics),
            )
            if not self._is_last_substep(dyn_substep):
                prognostic_states.swap()

    # NOTE: temporary, replaced in part 02 (collect): the views are collected by quantity
    # instead of spelled out by keyword.
    def _diffusion_views(
        self, prognostic_state: states.PrognosticState, dtime: ta.wpfloat
    ) -> tuple[diffusion.Diffusion.Input, diffusion.Diffusion.Output]:
        """The diffusion's views: the prognostics are diffused in place, so both sides share them."""
        vn, theta_v = prognostic_state.vn, prognostic_state.theta_v
        return (
            diffusion.Diffusion.Input(vn=vn, theta_v=theta_v, dtime=dtime),
            diffusion.Diffusion.Output(vn=vn, theta_v=theta_v),
        )

    # NOTE: temporary, replaced in part 02 (collect): the views are collected by quantity
    # instead of spelled out by keyword.
    def _advection_views(
        self, tracers: common_utils.TimeStepPair[states.TracerState], prep_adv: states.PrepAdvection
    ) -> tuple[tracer_advection.Advection.Input, tracer_advection.Advection.Output]:
        """The advection's views: the tracers at `current` in, at `next` out, with the fluxes."""
        now, next_ = tracers.current, tracers.next
        return (
            tracer_advection.Advection.Input(
                qv=now.qv,
                qc=now.qc,
                vn_traj=prep_adv.vn_traj,
                mass_flx_me=prep_adv.mass_flx_me,
                dtime=self.model_time_variables.dtime_in_seconds,
            ),
            tracer_advection.Advection.Output(qv=next_.qv, qc=next_.qc),
        )

    # NOTE: temporary, replaced in part 02 (collect): the views are collected by quantity
    # instead of spelled out by keyword.
    def _physics_views(
        self,
        prognostic_state: states.PrognosticState,
        tracer_state: states.TracerState,
        diagnostic_state: states.Diagnostics,
    ) -> tuple[physics_driver.PhysicsDriver.Input, physics_driver.PhysicsDriver.Output]:
        """
        The physics' views: the tendencies are applied in place, so both sides share the
        states. The physics diagnoses into the diagnostics the output also writes.
        """
        return (
            physics_driver.PhysicsDriver.Input(
                vn=prognostic_state.vn,
                exner=prognostic_state.exner,
                theta_v=prognostic_state.theta_v,
                rho=prognostic_state.rho,
                qv=tracer_state.qv,
                qc=tracer_state.qc,
                simulation_current_datetime=self.model_time_variables.simulation_current_datetime,
            ),
            physics_driver.PhysicsDriver.Output(
                vn=prognostic_state.vn,
                exner=prognostic_state.exner,
                theta_v=prognostic_state.theta_v,
                qv=tracer_state.qv,
                qc=tracer_state.qc,
                temperature=diagnostic_state.temperature,
                u=diagnostic_state.u,
            ),
        )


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
