from __future__ import annotations

from typing import Annotated

from model_proposed.common import component, quantities as qty, recipes, state
import ops


class Surface(component.Component["Surface.Input", "Surface.Output"]):
    class Input(state.State):
        temperature: Annotated[qty.Temperature.CellK, state.derived_by(recipes.TemperatureFromThetaExner)]

    class Output(state.State):
        sensible_heat_flux: qty.SensibleHeatFlux.Cell

    def run(self, input: Input, output: Output) -> Output:
        ops.surface(input.temperature, output.sensible_heat_flux)
        return output

