from __future__ import annotations

from typing import Annotated

from model_proposed.common import component, quantities as qty, recipes, state
import ops


class Muphys(component.Component["Muphys.Input", "Muphys.Output"]):
    class Input(state.State):
        te: Annotated[qty.Temperature.CellK, state.derived_by(recipes.TemperatureFromThetaExner)]
        qv: qty.Qv.CellK
        qc: qty.Qc.CellK

    class Output(state.State):
        tend_temperature: qty.TendencyOfTemperature.CellK
        tend_qv: qty.TendencyOfQv.CellK
        tend_qc: qty.TendencyOfQc.CellK
        pflx: qty.PrecipitationFlux.CellK

    def run(self, input: Input, output: Output) -> Output:
        ops.muphys(
            input.te, input.qv, input.qc, output.tend_temperature, output.tend_qv, output.tend_qc, output.pflx
        )
        return output

