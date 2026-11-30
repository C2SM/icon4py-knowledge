from typing import Any

from model_current.atmosphere.subgrid_scale_physics.tmx import data as tmx_data
from model_current.common.components.component_state import ComponentState


class State(ComponentState):
    def as_component_input(self, state: Any) -> dict[str, Any]:
        diagnostics = state.diagnostics
        return {
            "temperature": diagnostics.temperature,
            "u": diagnostics.u,
            "qv": state.tracers.qv,
            **{name: state.diagnostic_output(name) for name in tmx_data.FLUX_PORTS},
        }
