from __future__ import annotations

from model_proposed.common import component, field, quantities as qty, state
import ops


class Surface(component.Component["Surface.Input", "Surface.Output"]):
    class Input(state.State):
        temperature: field.Field[qty.TemperatureOnCellK]

    class Output(state.State):
        sensible_heat_flux: field.Field[qty.SensibleHeatFluxOnCell]

    def run(self, input: Input, output: Output) -> Output:
        ops.surface(input.temperature, output.sensible_heat_flux)
        return output

