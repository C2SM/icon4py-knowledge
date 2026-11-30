"""
Derivations, declared like any component: `Input`, `Output`, `run`.

The caller owns the output buffers, as for every component.
"""

from __future__ import annotations

from typing import Annotated

from model_proposed.common import component, quantities as qty, state
import ops


class TemperatureFromThetaExner(
    component.Component["TemperatureFromThetaExner.Input", "TemperatureFromThetaExner.Output"]
):
    class Input(state.State):
        theta_v: qty.ThetaV.CellK
        exner: qty.Exner.CellK

    class Output(state.State):
        temperature: qty.Temperature.CellK

    def run(self, input: Input, output: Output) -> Output:
        ops.compute_temperature(input.theta_v, input.exner, output.temperature)
        return output


class UFromVn(component.Component["UFromVn.Input", "UFromVn.Output"]):
    class Input(state.State):
        vn: qty.Vn.EdgeK

    class Output(state.State):
        u: qty.U.CellK

    def run(self, input: Input, output: Output) -> Output:
        ops.edge_2_cell_vector_rbf_interpolation(input.vn, output.u)
        return output


class VnTendencyFromUTendency(
    component.Component["VnTendencyFromUTendency.Input", "VnTendencyFromUTendency.Output"]
):
    class Input(state.State):
        tend_u: qty.TendencyOfU.CellK

    class Output(state.State):
        tend_vn: qty.TendencyOfVn.EdgeK

    def run(self, input: Input, output: Output) -> Output:
        ops.compute_vn_from_uv(input.tend_u, output.tend_vn)
        return output


class ExnerThetaFromTemperature(
    component.Component["ExnerThetaFromTemperature.Input", "ExnerThetaFromTemperature.Output"]
):
    """
    Exner and theta_v from the temperature the physics advanced (phy2dyn).

    It updates rather than derives: its outputs are among its inputs, and `output` may alias
    `input`. In icon4py it also reads rho and the virtual temperature and has an optional
    perturbed exner leaf on both sides, which picks one of its two programs.
    """

    class Input(state.State):
        temperature: Annotated[qty.Temperature.CellK, state.derived_by(TemperatureFromThetaExner)]
        exner: qty.Exner.CellK
        theta_v: qty.ThetaV.CellK

    class Output(state.State):
        exner: qty.Exner.CellK
        theta_v: qty.ThetaV.CellK

    def run(self, input: Input, output: Output) -> Output:
        ops.update_exner_and_theta_v(input.temperature, input.exner, input.theta_v, output.exner, output.theta_v)
        return output
