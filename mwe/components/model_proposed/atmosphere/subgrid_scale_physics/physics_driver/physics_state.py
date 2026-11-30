"""What the physics driver offers its processes each step."""

import datetime

from model_proposed.common import quantities as qty, state


class PhysicsState(state.State):
    """
    The state the physics processes read and advance in one step (ICON's dyn2phy).

    Every field leaf is a view, no copies: onto the physics driver's output, onto its input
    for the `rho` only the input has, and onto the outputs of the recipes the processes name
    for the temperature and u, which are present when a process reads them. The coupling is sequential: after each process the driver adds its
    tendencies to the temperature, u and the tracers in place, so the next process reads the
    advanced values. Each process collects its component's input from here and from the other
    processes' outputs; its time control reads `step_start`.
    """

    vn: qty.Vn.EdgeK
    exner: qty.Exner.CellK
    theta_v: qty.ThetaV.CellK
    rho: qty.Rho.CellK
    qv: qty.Qv.CellK
    qc: qty.Qc.CellK
    temperature: qty.Temperature.CellK | None = None
    u: qty.U.CellK | None = None
    step_start: datetime.datetime
