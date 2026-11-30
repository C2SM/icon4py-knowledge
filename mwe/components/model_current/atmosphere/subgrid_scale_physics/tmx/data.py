from typing import Final

from model_current.common.states import data, model

FLUX_PORTS: Final = ("sensible_heat_flux",)
TENDENCY_PORTS: Final = ("temperature", "u", "qv")
INPUTS_PROPERTIES: dict[str, model.FieldMetaData] = {
    "temperature": data.DIAGNOSTIC_CF_ATTRIBUTES["temperature"],
    "u": data.DIAGNOSTIC_CF_ATTRIBUTES["eastward_wind"],
    "qv": data.COMMON_TRACER_CF_ATTRIBUTES["qv"],
    **{name: data.SURFACE_CF_ATTRIBUTES[name] for name in FLUX_PORTS},
}
OUTPUTS_PROPERTIES: dict[str, model.FieldMetaData] = {
    "tend_temperature": data.TENDENCY_CF_ATTRIBUTES["temperature"],
    "tend_u": data.TENDENCY_CF_ATTRIBUTES["eastward_wind"],
    "tend_qv": data.TENDENCY_CF_ATTRIBUTES["qv"],
}
