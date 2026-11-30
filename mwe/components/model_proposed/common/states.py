"""The states the driver passes between the components."""

from __future__ import annotations

import dataclasses
from typing import Final

import icon4py.model.common.utils as common_utils

from model_proposed.common import quantities as qty, state


class PrognosticState(state.State):
    """ICON's t_nh_prog without the tracers: advanced once per dynamics substep."""

    rho: qty.Rho.CellK
    w: qty.W.CellK
    vn: qty.Vn.EdgeK
    exner: qty.Exner.CellK
    theta_v: qty.ThetaV.CellK


class TracerState(state.State):
    """
    The tracers of ICON's t_nh_prog, advanced once per model time step.

    The leaves are optional: `TracerConfig` says which tracers are active, the others are None.
    """

    qv: qty.Qv.CellK | None = None
    qc: qty.Qc.CellK | None = None


TRACERS: Final[tuple[str, ...]] = ("qv", "qc")


@dataclasses.dataclass(frozen=True)
class TracerConfig:
    """Which tracers are active in the model configuration."""

    qv: bool = False
    qc: bool = False

    @classmethod
    def from_ntracer(cls, ntracer: int) -> TracerConfig:
        return cls(**{name: i < ntracer for i, name in enumerate(TRACERS)})

    @property
    def active_names(self) -> tuple[str, ...]:
        return tuple(name for name in TRACERS if getattr(self, name))


class PrepAdvection(state.State):
    """The fluxes the dycore accumulates over the substeps for the tracer advection."""

    vn_traj: qty.TimeMeanVn.EdgeK
    mass_flx_me: qty.HorizontalMassFlux.EdgeK


class DycoreDiagnostics(state.State):
    """
    The diagnostics the dycore keeps from one substep to the next, owned by the driver.

    The advective tendency is a predictor/corrector pair the driver swaps between the substeps.
    """

    normal_wind_advective_tendency: common_utils.PredictorCorrectorPair[
        qty.NormalWindAdvectiveTendency.EdgeK
    ]
    """Declared as ddt_vn_apc_pc in ICON."""
    theta_v_at_cells_on_half_levels: qty.ThetaV.CellKHalf
    """Declared as theta_v_ic in ICON."""


class Diagnostics(state.State):
    """ICON's t_nh_diag fields the physics reads and the output writes."""

    temperature: qty.Temperature.CellK
    u: qty.U.CellK
