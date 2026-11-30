from __future__ import annotations

from model_proposed.common import component, field, quantities as qty, state
import ops


class Diffusion(component.Component["Diffusion.Input", "Diffusion.Output"]):
    class Input(state.State):
        vn: field.Field[qty.VnOnEdgeK]
        theta_v: field.Field[qty.ThetaVOnCellK]
        dtime: float

    class Output(state.State):
        vn: field.Field[qty.VnOnEdgeK]
        theta_v: field.Field[qty.ThetaVOnCellK]

    def run(self, input: Input, output: Output) -> Output:
        component.copy_to_output(input, output)
        ops.diffuse(output.vn, output.theta_v, input.dtime, output.vn, output.theta_v)
        return output
