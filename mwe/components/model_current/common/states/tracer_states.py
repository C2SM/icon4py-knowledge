from __future__ import annotations

import dataclasses
from collections.abc import Iterator
from typing import Final, NamedTuple

from icon4py.model.common import field_type_aliases as fa, type_alias as ta

import ops

TRACERS: Final[tuple[str, ...]] = ("qv", "qc")


class TracerField(NamedTuple):
    name: str
    field: fa.CellKField[ta.wpfloat]


@dataclasses.dataclass(frozen=True)
class TracerConfig:
    qv: bool = False
    qc: bool = False

    @classmethod
    def from_ntracer(cls, ntracer: int) -> TracerConfig:
        return cls(**{name: i < ntracer for i, name in enumerate(TRACERS)})

    @property
    def active_names(self) -> tuple[str, ...]:
        return tuple(name for name in TRACERS if getattr(self, name))


@dataclasses.dataclass
class TracerState:
    qv: fa.CellKField[ta.wpfloat] | None = None
    qc: fa.CellKField[ta.wpfloat] | None = None

    def active_fields(self) -> Iterator[TracerField]:
        for name in TRACERS:
            field = getattr(self, name)
            if field is not None:
                yield TracerField(name=name, field=field)

    def copy(self) -> TracerState:
        return TracerState(**{tracer.name: ops.copy(tracer.field) for tracer in self.active_fields()})


def initialize_tracer_state(tracer_config: TracerConfig) -> TracerState:
    return TracerState(**{name: ops.field(ops.CELL_K, name) for name in tracer_config.active_names})
