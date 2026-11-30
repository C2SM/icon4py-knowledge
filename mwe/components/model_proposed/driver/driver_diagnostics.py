from collections.abc import Collection
from typing import Any, Final

from model_proposed.common import field, states
from model_proposed.driver import driver_output_sources
import ops

DIAGNOSTIC_VARIABLES: Final[tuple[str, ...]] = tuple(driver_output_sources.standard_names(states.Diagnostics).values())


class DiagnosticsComputer:
    def __init__(self, *, variables: Collection[str]) -> None:
        self._variables = frozenset(variables)

    def compute(
        self,
        prognostic_state: states.PrognosticState,
        diagnostic_state: states.Diagnostics,
        variables: Collection[str],
    ) -> dict[str, field.Field[Any, Any, Any]]:
        requested = frozenset(variables)
        assert requested <= self._variables
        if diagnostic_state.temperature.quantity.standard_name in requested:
            ops.compute_temperature(prognostic_state.theta_v, prognostic_state.exner, diagnostic_state.temperature)
        if diagnostic_state.u.quantity.standard_name in requested:
            ops.edge_2_cell_vector_rbf_interpolation(prognostic_state.vn, diagnostic_state.u)
        return {
            name: field_
            for name, field_ in driver_output_sources.by_standard_name(diagnostic_state).items()
            if name in requested
        }
