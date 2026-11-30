from __future__ import annotations

from model_proposed.common import component, field, quantities as qty, state
import ops


class Muphys(component.Component["Muphys.Input", "Muphys.Output"]):
    class Input(state.State):
        te: field.Field[qty.TemperatureOnCellK]
        qv: field.Field[qty.QvOnCellK]
        qc: field.Field[qty.QcOnCellK]

    class Output(state.State):
        tend_temperature: field.Field[qty.TendencyOfTemperatureOnCellK]
        tend_qv: field.Field[qty.TendencyOfQvOnCellK]
        tend_qc: field.Field[qty.TendencyOfQcOnCellK]
        pflx: field.Field[qty.PrecipitationFluxOnCellK]

    def run(self, input: Input, output: Output) -> Output:
        ops.muphys(
            input.te, input.qv, input.qc, output.tend_temperature, output.tend_qv, output.tend_qc, output.pflx
        )
        return output

