import datetime
from typing import Any

from model_current.atmosphere.subgrid_scale_physics.tmx import data as tmx_data, tmx_states
from model_current.common.states import model
import ops


class TmxComponent:
    inputs_properties = tmx_data.INPUTS_PROPERTIES
    outputs_properties = tmx_data.OUTPUTS_PROPERTIES

    def __init__(self) -> None:
        self._tendency_state = tmx_states.TmxTendencyState(
            tend_temperature=ops.field(ops.CELL_K), tend_u=ops.field(ops.CELL_K), tend_qv=ops.field(ops.CELL_K)
        )

    def __call__(self, state: dict[str, model.DataField], time_step: datetime.datetime) -> dict[str, model.DataField]:
        ts = self._tendency_state
        ops.tmx(
            state["temperature"],
            state["u"],
            state["qv"],
            state["sensible_heat_flux"],
            ts.tend_temperature,
            ts.tend_u,
            ts.tend_qv,
        )
        return {f"tend_{name}": getattr(ts, f"tend_{name}") for name in tmx_data.TENDENCY_PORTS}

    def bind_output_buffers(self, buffers: dict[str, Any]) -> None:
        pass
