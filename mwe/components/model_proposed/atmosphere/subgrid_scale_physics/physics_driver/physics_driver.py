from __future__ import annotations

import datetime
from collections.abc import Mapping, Sequence
from typing import Any

import gt4py.next as gtx

from model_proposed.atmosphere.subgrid_scale_physics.physics_driver import physics_process, physics_state
from model_proposed.common import component, field, quantities as qty, quantity, state
import ops


class PhysicsDriver(component.Component["PhysicsDriver.Input", "PhysicsDriver.Output"]):
    """
    Runs the physics processes under ICON AES's sequential coupling (aes_phy_main).

    In one step the physics state is diagnosed once from the prognostics, then the processes
    run in list order. Each process's tendencies are summed over the processes and added to
    the physics state in place before the next one runs. At the end exner, theta_v and vn are
    updated once from the advanced state and the summed wind tendencies (phy2dyn).
    """

    class Input(state.State):
        vn: field.Field[qty.VnOnEdgeK]
        exner: field.Field[qty.ExnerOnCellK]
        theta_v: field.Field[qty.ThetaVOnCellK]
        rho: field.Field[qty.RhoOnCellK]
        qv: field.Field[qty.QvOnCellK] | None = None
        qc: field.Field[qty.QcOnCellK] | None = None
        simulation_current_datetime: datetime.datetime

    class Output(state.State):
        vn: field.Field[qty.VnOnEdgeK]
        exner: field.Field[qty.ExnerOnCellK]
        theta_v: field.Field[qty.ThetaVOnCellK]
        qv: field.Field[qty.QvOnCellK] | None = None
        qc: field.Field[qty.QcOnCellK] | None = None
        temperature: field.Field[qty.TemperatureOnCellK]
        u: field.Field[qty.UOnCellK]

    def __init__(
        self,
        processes: Sequence[physics_process.PhysicsProcess[Any, Any]],
        *,
        dtime: datetime.timedelta,
        sizes: Mapping[gtx.Dimension, int],
    ) -> None:
        self.dtime = dtime
        self._sizes = sizes
        self._process_outputs: dict[physics_process.PhysicsProcess[Any, Any], state.State] = {
            process: state.allocate(process.Output, sizes) for process in processes
        }
        # NOTE: temporary, replaced in part 02 (collect): goes with the physics state.
        self._computed_by_processes: dict[type[quantity.Quantity], field.Field[Any]] = {}
        for process_output in self._process_outputs.values():
            for name, field_ in state.fields(process_output).items():
                if field_.quantity in physics_state.COMPUTED_BY_PROCESSES:
                    if field_.quantity in self._computed_by_processes:
                        raise ValueError(f"Duplicate output: '{name}' is computed by more than one physics process.")
                    self._computed_by_processes[field_.quantity] = field_
        self._state_leaves = {q: name for name, q in state.leaf_quantities(physics_state.PhysicsState).items()}
        # NOTE: temporary, replaced in parts 07 (tendencies) and 08 (updates)
        self.accumulators: dict[type[quantity.Quantity], field.Field[Any]] = {}
        self._vn_tendency = ops.field(ops.EDGE_K)

    def run(self, input: Input, output: Output) -> Output:
        dt_seconds = self.dtime.total_seconds()
        component.copy_to_output(input, output)
        # NOTE: temporary, replaced in parts 04 (recipes) and 05 (derived inputs), see `_diagnose`.
        pstate = self._diagnose(input, output)
        # NOTE: temporary, replaced in parts 07 (tendencies) and 08 (updates)
        self._zero_accumulators()
        for process, process_output in self._process_outputs.items():
            process.run(pstate, process_output)
            self._accumulate_tendencies(process_output)
            self._update_state(pstate, process_output, dt_seconds)
        self._update_prognostics(pstate, dt_seconds, output)
        return output

    def diagnostic_fields(self) -> dict[str, field.Field[Any]]:
        """The processes' diagnostic (non-tendency) outputs, by the standard name of their quantity."""
        fields: dict[str, field.Field[Any]] = {}
        for process_output in self._process_outputs.values():
            # NOTE: temporary, replaced in part 07 (tendencies)
            for field_ in state.fields(process_output, exclude=quantity.Tendency).values():
                if (name := field_.quantity.standard_name) is not None:
                    fields[name] = field_
        return fields

    # NOTE: temporary, replaced in parts 04 (recipes) and 05 (derived inputs): the
    # diagnostics become recipes, which the processes define on their `Input`, and `_diagnose` goes.
    def _diagnose(self, input: Input, output: Output) -> physics_state.PhysicsState:
        """
        The physics state and the diagnostics derived from `input` into `output` (dyn2phy).

        The fields the processes advance (the tracers and the diagnostics) are the ones of
        `output`, which continues `input`; the others are read only and stay the ones of `input`.
        """
        pstate = physics_state.PhysicsState(
            vn=input.vn,
            exner=input.exner,
            theta_v=input.theta_v,
            rho=input.rho,
            qv=field.require(output.qv, "qv"),
            qc=field.require(output.qc, "qc"),
            temperature=output.temperature,
            u=output.u,
            **{self._state_leaves[q]: f for q, f in self._computed_by_processes.items()},
            step_start=input.simulation_current_datetime - self.dtime,
        )
        ops.compute_temperature(pstate.theta_v, pstate.exner, pstate.temperature)
        ops.edge_2_cell_vector_rbf_interpolation(pstate.vn, pstate.u)
        return pstate

    # NOTE: temporary, replaced in parts 07 (tendencies) and 08 (updates): 07 keys the
    # accumulators by the tendency's parent quantity; 08 replaces `_zero_accumulators`,
    # `_accumulate_tendencies`, `_update_state` and `_update_prognostics` with the updates each
    # process declares.
    def _zero_accumulators(self) -> None:
        for accumulator in self.accumulators.values():
            accumulator.ndarray[...] = 0.0  # type: ignore[index]  # NDArrayObject declares no __setitem__

    def _accumulate_tendencies(self, output: state.State) -> None:
        """Add every `Tendency` leaf of a process output to the sum of its quantity."""
        for field_ in state.fields(output, kind=quantity.Tendency).values():
            if (accumulator := self.accumulators.get(field_.quantity)) is None:
                accumulator = self.accumulators[field_.quantity] = field.zeros(field_.quantity, self._sizes)
            accumulator.ndarray[...] += field_.ndarray  # type: ignore[index]  # NDArrayObject declares no __setitem__

    def _update_state(self, pstate: physics_state.PhysicsState, output: state.State, dt_seconds: float) -> None:
        """
        Add a process's tendencies to the physics state in place: field += dt * tendency.

        The next process reads the advanced temperature, u and tracers (ICON AES `fc_xxx = 1`).
        """
        targets: dict[type[quantity.Quantity], field.Field[Any]] = {
            qty.TendencyOfTemperatureOnCellK: pstate.temperature,
            qty.TendencyOfUOnCellK: pstate.u,
            qty.TendencyOfQvOnCellK: pstate.qv,
            qty.TendencyOfQcOnCellK: pstate.qc,
        }
        for name, tendency in state.fields(output, kind=quantity.Tendency).items():
            if (target := targets.get(tendency.quantity)) is None:
                raise ValueError(f"Tendency output '{name}' is not the tendency of an advanced field.")
            ops.apply_tendency(target, tendency, dt_seconds)

    def _update_prognostics(self, pstate: physics_state.PhysicsState, dt_seconds: float, output: Output) -> None:
        """Exner, theta_v and vn into `output`, once (phy2dyn)."""
        ops.update_exner_and_theta_v(pstate.temperature, pstate.exner, pstate.theta_v, output.exner, output.theta_v)
        if (tend_u := self.accumulators.get(qty.TendencyOfUOnCellK)) is not None:
            ops.compute_vn_from_uv(tend_u, self._vn_tendency)
            ops.apply_tendency(output.vn, self._vn_tendency, dt_seconds)
