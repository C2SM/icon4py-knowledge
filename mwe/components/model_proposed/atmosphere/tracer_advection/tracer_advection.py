from __future__ import annotations

from model_proposed.common import component, field, quantities as qty, state, states
import ops


class Advection(component.Component["Advection.Input", "Advection.Output"]):
    class Input(state.State):
        qv: field.Field[qty.QvOnCellK] | None = None
        qc: field.Field[qty.QcOnCellK] | None = None
        vn_traj: field.Field[qty.TimeMeanVnOnEdgeK]
        mass_flx_me: field.Field[qty.HorizontalMassFluxOnEdgeK]
        dtime: float

    class Output(state.State):
        qv: field.Field[qty.QvOnCellK] | None = None
        qc: field.Field[qty.QcOnCellK] | None = None

    def run(self, input: Input, output: Output) -> Output:
        for name in states.TRACERS:
            if (tracer_now := getattr(input, name)) is None:
                continue
            ops.advect(tracer_now, getattr(output, name), input.vn_traj, input.mass_flx_me, input.dtime)
        return output
