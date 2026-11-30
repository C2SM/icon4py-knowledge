from __future__ import annotations

from model_proposed.atmosphere.subgrid_scale_physics.physics_driver import physics_state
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


# NOTE: temporary, replaced in part 02 (collect): `collect(Surface.Input, ...)`,
# by quantity, instead of by hand.
def collect_input(state: physics_state.PhysicsState) -> Surface.Input:
    """The surface input from the physics state (no copies)."""
    return Surface.Input(temperature=state.temperature)
