from __future__ import annotations

from typing import Annotated

from model_proposed.common import component, quantities as qty, recipes, state
import ops


class Tmx(component.Component["Tmx.Input", "Tmx.Output"]):
    class Input(state.State):
        temperature: Annotated[qty.Temperature.CellK, state.derived_by(recipes.TemperatureFromThetaExner)]
        u: Annotated[qty.U.CellK, state.derived_by(recipes.UFromVn)]
        qv: qty.Qv.CellK
        sensible_heat_flux: qty.SensibleHeatFlux.Cell

    class Output(state.State):
        tend_temperature: qty.TendencyOfTemperature.CellK
        tend_u: qty.TendencyOfU.CellK
        tend_qv: qty.TendencyOfQv.CellK

    def run(self, input: Input, output: Output) -> Output:
        ops.tmx(
            input.temperature,
            input.u,
            input.qv,
            input.sensible_heat_flux,
            output.tend_temperature,
            output.tend_u,
            output.tend_qv,
        )
        return output

