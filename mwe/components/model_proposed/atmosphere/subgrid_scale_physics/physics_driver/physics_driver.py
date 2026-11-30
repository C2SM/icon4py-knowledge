from __future__ import annotations

import datetime
from collections.abc import Mapping, Sequence
from typing import Any

import gt4py.next as gtx

from model_proposed.atmosphere.subgrid_scale_physics.physics_driver import physics_process, physics_state
from model_proposed.common import component, derivation, field, quantities as qty, quantity, recipes, state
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
        vn: qty.Vn.EdgeK
        exner: qty.Exner.CellK
        theta_v: qty.ThetaV.CellK
        rho: qty.Rho.CellK
        qv: qty.Qv.CellK | None = None
        qc: qty.Qc.CellK | None = None
        simulation_current_datetime: datetime.datetime

    class Output(state.State):
        vn: qty.Vn.EdgeK
        exner: qty.Exner.CellK
        theta_v: qty.ThetaV.CellK
        qv: qty.Qv.CellK | None = None
        qc: qty.Qc.CellK | None = None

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
        for process in processes:
            process.sources = tuple(o for p, o in self._process_outputs.items() if p is not process)
        # NOTE: temporary, replaced in parts 07 (tendencies) and 08 (updates)
        self.accumulators: dict[type[quantity.Quantity], field.Field[Any, Any, Any]] = {}
        self._exner_theta_from_temperature = recipes.ExnerThetaFromTemperature()
        # the recipes the processes and phy2dyn name, run once per step at entry (dyn2phy)
        self._resolution = derivation.resolve(
            [*(process.component for process in processes), self._exner_theta_from_temperature],
            sizes,
            coupling="the physics couples its processes sequentially",
        )
        self._vn_tendency_from_u_tendency = recipes.VnTendencyFromUTendency()
        self._vn_tendency = state.allocate(recipes.VnTendencyFromUTendency.Output, sizes)

    def run(self, input: Input, output: Output) -> Output:
        dt_seconds = self.dtime.total_seconds()
        component.copy_to_output(input, output)
        # dyn2phy: the physics state is `output`, which continues `input`, the `rho` only `input`
        # has, and what the recipes the processes name derive from them
        pstate = state.collect(
            physics_state.PhysicsState,
            output,
            *self._resolution.provide(output),
            rho=input.rho,
            step_start=input.simulation_current_datetime - self.dtime,
        )
        # NOTE: temporary, replaced in parts 07 (tendencies) and 08 (updates)
        self._zero_accumulators()
        for process, process_output in self._process_outputs.items():
            process.run(pstate, process_output)
            self._accumulate_tendencies(process_output)
            self._update_state(pstate, process_output, dt_seconds)
        self._update_prognostics(pstate, dt_seconds, output)
        return output

    def diagnostic_fields(self) -> dict[str, field.Field[Any, Any, Any]]:
        """The processes' diagnostic (non-tendency) outputs, by the standard name of their quantity."""
        fields: dict[str, field.Field[Any, Any, Any]] = {}
        for process_output in self._process_outputs.values():
            # NOTE: temporary, replaced in part 07 (tendencies)
            for field_ in state.fields(process_output, exclude=quantity.Tendency).values():
                if (name := field_.quantity.standard_name) is not None:
                    fields[name] = field_
        return fields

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
                accumulator = self.accumulators[field_.quantity] = field.Field(
                    field_.quantity, gtx.zeros(field_.domain, dtype=field_.dtype)
                )
            accumulator.ndarray[...] += field_.ndarray  # type: ignore[index]  # NDArrayObject declares no __setitem__

    def _update_state(self, pstate: physics_state.PhysicsState, output: state.State, dt_seconds: float) -> None:
        """
        Add a process's tendencies to the physics state in place: field += dt * tendency.

        The next process reads the advanced temperature, u and tracers (ICON AES `fc_xxx = 1`).
        """
        targets: dict[type[quantity.Quantity], field.Field[Any, Any, Any] | None] = {
            qty.TendencyOfTemperature: pstate.temperature,
            qty.TendencyOfU: pstate.u,
            qty.TendencyOfQv: pstate.qv,
            qty.TendencyOfQc: pstate.qc,
        }
        for name, tendency in state.fields(output, kind=quantity.Tendency).items():
            if (target := targets.get(tendency.quantity)) is None:
                raise ValueError(f"Tendency output '{name}' is not the tendency of an advanced field.")
            ops.apply_tendency(target, tendency, dt_seconds)

    def _update_prognostics(self, pstate: physics_state.PhysicsState, dt_seconds: float, output: Output) -> None:
        """Exner, theta_v and vn into `output`, once (phy2dyn)."""
        exner_theta = self._exner_theta_from_temperature
        exner_theta.run(state.collect(exner_theta.Input, pstate), state.collect(exner_theta.Output, output))
        if (tend_u := self.accumulators.get(qty.TendencyOfU)) is not None:
            # the sum is a bare field, not a state: its view is built by keyword
            self._vn_tendency_from_u_tendency.run(
                recipes.VnTendencyFromUTendency.Input(tend_u=tend_u), self._vn_tendency
            )
            ops.apply_tendency(output.vn, self._vn_tendency.tend_vn, dt_seconds)
