from collections.abc import Collection
from typing import Any, Final

from model_proposed.common import field, recipes, state, states
from model_proposed.driver import driver_output_sources

DIAGNOSTIC_VARIABLES: Final[tuple[str, ...]] = tuple(driver_output_sources.standard_names(states.Diagnostics).values())


class DiagnosticsComputer:
    def __init__(self, *, variables: Collection[str]) -> None:
        self._variables = frozenset(variables)
        self._temperature_from_theta_exner = recipes.TemperatureFromThetaExner()
        self._u_from_vn = recipes.UFromVn()

    def compute(
        self,
        prognostic_state: states.PrognosticState,
        diagnostic_state: states.Diagnostics,
        variables: Collection[str],
    ) -> dict[str, field.Field[Any, Any, Any]]:
        requested = frozenset(variables)
        assert requested <= self._variables
        # NOTE: temporary, replaced in part 06 (io-config): the output derives what it is asked for
        if diagnostic_state.temperature.quantity.standard_name in requested:
            temperature = self._temperature_from_theta_exner
            temperature.run(
                state.collect(temperature.Input, prognostic_state), state.collect(temperature.Output, diagnostic_state)
            )
        if diagnostic_state.u.quantity.standard_name in requested:
            u = self._u_from_vn
            u.run(state.collect(u.Input, prognostic_state), state.collect(u.Output, diagnostic_state))
        return {
            name: field_
            for name, field_ in driver_output_sources.by_standard_name(diagnostic_state).items()
            if name in requested
        }
