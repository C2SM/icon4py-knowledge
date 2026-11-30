"""What the physics driver offers its processes each step."""

import datetime

from model_proposed.common import field, quantities as qty, state


class PhysicsState(state.State):
    """
    The state the physics processes read and advance in one step (ICON's dyn2phy).

    Every field leaf is a view onto the physics driver's output, no copies, except `rho`, which
    only its input has. The coupling is sequential: after each process the driver adds its
    tendencies to the temperature, u and the tracers in place, so the next process reads the
    advanced values. Each process collects its component's input from here and from the other
    processes' outputs; its time control reads `step_start`.
    """

    vn: field.Field[qty.VnOnEdgeK]
    exner: field.Field[qty.ExnerOnCellK]
    theta_v: field.Field[qty.ThetaVOnCellK]
    rho: field.Field[qty.RhoOnCellK]
    qv: field.Field[qty.QvOnCellK]
    qc: field.Field[qty.QcOnCellK]
    temperature: field.Field[qty.TemperatureOnCellK]
    u: field.Field[qty.UOnCellK]
    step_start: datetime.datetime
