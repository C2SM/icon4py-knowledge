import dataclasses

from icon4py.model.common import field_type_aliases as fa, type_alias as ta


@dataclasses.dataclass
class TmxTendencyState:
    tend_temperature: fa.CellKField[ta.wpfloat]
    tend_u: fa.CellKField[ta.wpfloat]
    tend_qv: fa.CellKField[ta.wpfloat]
