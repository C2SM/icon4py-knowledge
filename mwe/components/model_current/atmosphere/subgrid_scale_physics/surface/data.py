import dataclasses

from icon4py.model.common import dimension as dims

from model_current.common.states import data, model

INPUTS_PROPERTIES: dict[str, model.FieldMetaData] = {
    "temperature": data.DIAGNOSTIC_CF_ATTRIBUTES["temperature"],
}
OUTPUTS_PROPERTIES: dict[str, model.FieldMetaData] = {
    "sensible_heat_flux": dataclasses.replace(data.SURFACE_CF_ATTRIBUTES["sensible_heat_flux"], dims=(dims.CellDim,)),
}
