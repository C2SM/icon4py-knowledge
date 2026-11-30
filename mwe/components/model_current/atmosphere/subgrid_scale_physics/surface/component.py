import datetime

from icon4py.model.common import field_type_aliases as fa, type_alias as ta

from model_current.atmosphere.subgrid_scale_physics.surface import data as surface_data
from model_current.common.states import model
import ops


class SurfaceComponent:
    inputs_properties = surface_data.INPUTS_PROPERTIES
    outputs_properties = surface_data.OUTPUTS_PROPERTIES

    def __init__(self) -> None:
        self._sensible_heat_flux: fa.CellField[ta.wpfloat] = ops.field(ops.CELL)

    def __call__(self, state: dict[str, model.DataField], time_step: datetime.datetime) -> dict[str, model.DataField]:
        ops.surface(state["temperature"], self._sensible_heat_flux)
        return {"sensible_heat_flux": self._sensible_heat_flux}

    def bind_output_buffers(self, buffers: dict[str, fa.CellField[ta.wpfloat]]) -> None:
        self._sensible_heat_flux = buffers["sensible_heat_flux"]
