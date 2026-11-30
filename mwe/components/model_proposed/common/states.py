"""The states the driver passes between the components."""

from __future__ import annotations

import dataclasses
from typing import Final

import icon4py.model.common.utils as common_utils

from model_proposed.common import field, quantities as qty, state


class PrognosticState(state.State):
    """ICON's t_nh_prog without the tracers: advanced once per dynamics substep."""

    rho: field.Field[qty.RhoOnCellK]
    w: field.Field[qty.WOnCellK]
    vn: field.Field[qty.VnOnEdgeK]
    exner: field.Field[qty.ExnerOnCellK]
    theta_v: field.Field[qty.ThetaVOnCellK]


class TracerState(state.State):
    """
    The tracers of ICON's t_nh_prog, advanced once per model time step.

    The leaves are optional: `TracerConfig` says which tracers are active, the others are None.
    """

    qv: field.Field[qty.QvOnCellK] | None = None
    qc: field.Field[qty.QcOnCellK] | None = None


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

    # TODO(jcanton, msimberg): part 02 fix this. If vn_traj keeps sharing VnOnEdgeK with vn, `collect`
    # either raises AmbiguousSource or quietly picks the wrong buffer.
    vn_traj: field.Field[qty.VnOnEdgeK]
    mass_flx_me: field.Field[qty.HorizontalMassFluxOnEdgeK]


class DycoreDiagnostics(state.State):
    """
    The diagnostics the dycore keeps from one substep to the next, owned by the driver.

    The advective tendency is a predictor/corrector pair the driver swaps between the substeps.
    """

    normal_wind_advective_tendency: common_utils.PredictorCorrectorPair[
        field.Field[qty.NormalWindAdvectiveTendencyOnEdgeK]
    ]
    """Declared as ddt_vn_apc_pc in ICON."""
    theta_v_at_cells_on_half_levels: field.Field[qty.ThetaVOnCellKHalf]
    """Declared as theta_v_ic in ICON."""


class Diagnostics(state.State):
    """ICON's t_nh_diag fields the physics reads and the output writes."""

    temperature: field.Field[qty.TemperatureOnCellK]
    u: field.Field[qty.UOnCellK]
