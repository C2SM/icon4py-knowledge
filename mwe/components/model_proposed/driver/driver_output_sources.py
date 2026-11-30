"""
The output variables of the model state and of the physics, as typed fields by standard name.

A variable is named by the standard name of its quantity; a field whose quantity has no
standard name is not offered.
"""

from typing import Any, Final

from model_proposed.common import field, state, states


def standard_names(cls: type[state.State]) -> dict[str, str]:
    """The standard name of each leaf of a `State` class that has one, by leaf name."""
    return {
        name: standard_name
        for name, quantity_ in state.leaf_quantities(cls).items()
        if (standard_name := quantity_.standard_name) is not None
    }


def by_standard_name(some_state: state.State) -> dict[str, field.Field[Any, Any, Any]]:
    """The present leaves of a state that have a standard name, by that name."""
    return {
        name: field_
        for field_ in state.fields(some_state).values()
        if (name := field_.quantity.standard_name) is not None
    }


PROGNOSTIC_VARIABLES: Final[tuple[str, ...]] = tuple(standard_names(states.PrognosticState).values())


def tracer_variables(tracer_config: states.TracerConfig) -> tuple[str, ...]:
    """The output variables of the active tracers."""
    names = standard_names(states.TracerState)
    return tuple(names[name] for name in tracer_config.active_names)
