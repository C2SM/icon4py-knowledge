from collections.abc import Collection
from typing import Final

from model_current.common.states import diagnostic_state as diagnostics, prognostic_state as prognostics
import ops

_DIAGNOSTIC_STATE_FIELDS: Final[dict[str, str]] = {"eastward_wind": "u", "temperature": "temperature"}
DIAGNOSTIC_VARIABLES: Final[list[str]] = list(_DIAGNOSTIC_STATE_FIELDS)


class DiagnosticsComputer:
    def __init__(self, *, variables: Collection[str]) -> None:
        self._variables = frozenset(variables)

    def compute(
        self,
        prognostic_state: prognostics.PrognosticState,
        diagnostic_state: diagnostics.DiagnosticState,
        variables: Collection[str],
    ) -> dict[str, ops.Field]:
        requested = frozenset(variables)
        assert requested <= self._variables
        if "temperature" in requested:
            ops.compute_temperature(prognostic_state.theta_v, prognostic_state.exner, diagnostic_state.temperature)
        if "eastward_wind" in requested:
            ops.edge_2_cell_vector_rbf_interpolation(prognostic_state.vn, diagnostic_state.u)
        return {
            name: getattr(diagnostic_state, field)
            for name, field in _DIAGNOSTIC_STATE_FIELDS.items()
            if name in requested
        }
