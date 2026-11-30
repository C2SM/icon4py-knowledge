from __future__ import annotations

from model_proposed.common import component, quantities as qty, state, states
import ops


class Advection(component.Component["Advection.Input", "Advection.Output"]):
    class Input(state.State):
        qv: qty.Qv.CellK | None = None
        qc: qty.Qc.CellK | None = None
        vn_traj: qty.TimeMeanVn.EdgeK
        mass_flx_me: qty.HorizontalMassFlux.EdgeK
        dtime: float

    class Output(state.State):
        qv: qty.Qv.CellK | None = None
        qc: qty.Qc.CellK | None = None

    def run(self, input: Input, output: Output) -> Output:
        for name in states.TRACERS:
            if (tracer_now := getattr(input, name)) is None:
                continue
            ops.advect(tracer_now, getattr(output, name), input.vn_traj, input.mass_flx_me, input.dtime)
        return output
