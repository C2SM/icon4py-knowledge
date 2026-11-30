"""What the physics driver offers its processes each step."""

import datetime
from typing import Final

from model_proposed.common import field, quantities as qty, quantity, state


# NOTE: temporary, replaced in part 02 (collect): the processes collect from the physics
# driver's states and from each other's outputs by quantity.
class PhysicsState(state.State):
    """
    The state the physics processes read and advance in one step (ICON's dyn2phy).

    Every field leaf is a view, no copies: onto the driver's input (the prognostics), onto its
    output (the tracers and the diagnostics), or, for the surface flux, onto the output of the
    surface process. The coupling is sequential: after each process the driver adds its
    tendencies to the temperature, u and the tracers in place, so the next process reads the
    advanced values. Each process picks its component's input from here by hand (its
    `collect_input`); its time control reads `step_start`.
    """

    vn: field.Field[qty.VnOnEdgeK]
    exner: field.Field[qty.ExnerOnCellK]
    theta_v: field.Field[qty.ThetaVOnCellK]
    rho: field.Field[qty.RhoOnCellK]
    qv: field.Field[qty.QvOnCellK]
    qc: field.Field[qty.QcOnCellK]
    temperature: field.Field[qty.TemperatureOnCellK]
    u: field.Field[qty.UOnCellK]
    sensible_heat_flux: field.Field[qty.SensibleHeatFluxOnCell] | None = None
    step_start: datetime.datetime


# NOTE: temporary, replaced in part 02 (collect): goes with the physics state.
COMPUTED_BY_PROCESSES: Final[frozenset[type[quantity.Quantity]]] = frozenset({qty.SensibleHeatFluxOnCell})
