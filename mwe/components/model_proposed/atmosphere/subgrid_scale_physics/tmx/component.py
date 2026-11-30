from __future__ import annotations

from model_proposed.common import component, field, quantities as qty, state
import ops


class Tmx(component.Component["Tmx.Input", "Tmx.Output"]):
    class Input(state.State):
        temperature: field.Field[qty.TemperatureOnCellK]
        u: field.Field[qty.UOnCellK]
        qv: field.Field[qty.QvOnCellK]
        sensible_heat_flux: field.Field[qty.SensibleHeatFluxOnCell]

    class Output(state.State):
        tend_temperature: field.Field[qty.TendencyOfTemperatureOnCellK]
        tend_u: field.Field[qty.TendencyOfUOnCellK]
        tend_qv: field.Field[qty.TendencyOfQvOnCellK]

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

