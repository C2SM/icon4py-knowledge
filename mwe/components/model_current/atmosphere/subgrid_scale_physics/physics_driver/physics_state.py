from collections.abc import Iterator, Mapping
from typing import Final, NamedTuple

import gt4py.next as gtx

from model_current.common.states import diagnostic_state, model, prognostic_state as prognostics, tracer_states
import ops

MOISTURE_SPECIES: Final = ("qv", "qc")


def tendency_name(name: str) -> str:
    return f"tend_{name}"


class DiagnosticOutput(NamedTuple):
    process_name: str
    name: str
    metadata: model.FieldMetaData
    field: ops.Field


class PhysicsState:
    def __init__(self) -> None:
        self._vn_tendency = ops.field(ops.EDGE_K)
        self.exner: ops.Field | None = None
        self.theta_v: ops.Field | None = None
        self.rho: ops.Field | None = None
        self.vn: ops.Field | None = None
        self.tracers: tracer_states.TracerState | None = None
        self._diagnostics: diagnostic_state.DiagnosticState | None = None
        self._process_diagnostics: dict[str, dict[str, ops.Field]] = {}
        self._process_diagnostics_metadata: dict[str, dict[str, model.FieldMetaData]] = {}

    @property
    def diagnostics(self) -> diagnostic_state.DiagnosticState:
        assert self._diagnostics is not None, "compute_diagnostics must run first"
        return self._diagnostics

    def compute_diagnostics(
        self,
        prognostic: prognostics.PrognosticState,
        tracers: tracer_states.TracerState,
        diagnostics: diagnostic_state.DiagnosticState,
    ) -> None:
        if missing := [name for name in MOISTURE_SPECIES if getattr(tracers, name) is None]:
            raise ValueError(f"Physics requires all moisture species to be active, missing: {missing}.")
        self.exner = prognostic.exner
        self.theta_v = prognostic.theta_v
        self.rho = prognostic.rho
        self.vn = prognostic.vn
        self.tracers = tracers
        self._diagnostics = diagnostics
        ops.compute_temperature(prognostic.theta_v, prognostic.exner, self.diagnostics.temperature)
        ops.edge_2_cell_vector_rbf_interpolation(prognostic.vn, self.diagnostics.u)

    def update(
        self, outputs: dict[str, ops.Field], outputs_properties: dict[str, model.FieldMetaData], dt_seconds: float
    ) -> None:
        if not outputs:
            return
        tracers = self.tracers
        assert tracers is not None, "compute_diagnostics must run first"
        targets = {
            tendency_name("temperature"): self.diagnostics.temperature,
            tendency_name("u"): self.diagnostics.u,
            **{tendency_name(name): getattr(tracers, name) for name in MOISTURE_SPECIES},
        }
        for name, props in outputs_properties.items():
            if props.kind != model.FieldKind.TENDENCY:
                continue
            if (target := targets.get(name)) is None:
                raise ValueError(f"Tendency output '{name}' is not the tendency of an advanced field.")
            ops.apply_tendency(target, outputs[name], dt_seconds)

    def allocate_process_diagnostics(
        self, process_name: str, outputs_properties: Mapping[str, model.FieldMetaData]
    ) -> dict[str, ops.Field]:
        buffers: dict[str, ops.Field] = {}
        metadata: dict[str, model.FieldMetaData] = {}
        for name, props in outputs_properties.items():
            if props.kind == model.FieldKind.TENDENCY:
                continue
            if (provider := self._provider_of(name)) is not None:
                raise ValueError(f"Diagnostic output '{name}' is already provided by process '{provider}'.")
            assert props.dims is not None
            buffers[name] = ops.field(tuple(props.dims))
            metadata[name] = props
        self._process_diagnostics[process_name] = buffers
        self._process_diagnostics_metadata[process_name] = metadata
        return buffers

    def _provider_of(self, name: str) -> str | None:
        return next((p for p, buffers in self._process_diagnostics.items() if name in buffers), None)

    def diagnostic_output(self, name: str) -> ops.Field:
        if (provider := self._provider_of(name)) is None:
            raise KeyError(f"No process provides the diagnostic '{name}'; is the process computing it enabled?")
        return self._process_diagnostics[provider][name]

    def diagnostic_outputs(self) -> Iterator[DiagnosticOutput]:
        for process_name, buffers in self._process_diagnostics.items():
            for name, field in buffers.items():
                yield DiagnosticOutput(process_name, name, self._process_diagnostics_metadata[process_name][name], field)

    def update_prognostics(self, sums: Mapping[str, ops.Field], dt_seconds: float) -> None:
        assert self.exner is not None and self.theta_v is not None and self.vn is not None
        ops.update_exner_and_theta_v(
            self.diagnostics.temperature, self.exner, self.theta_v, self.exner, self.theta_v
        )
        if tendency_name("u") in sums:
            ops.compute_vn_from_uv(sums[tendency_name("u")], self._vn_tendency)
            ops.apply_tendency(self.vn, self._vn_tendency, dt_seconds)


class Tendencies:
    def __init__(self) -> None:
        self._sums: dict[str, ops.Field] = {}

    @property
    def sums(self) -> Mapping[str, ops.Field]:
        return self._sums

    def zero(self) -> None:
        for buffer in self._sums.values():
            ops.arr(buffer)[...] = 0.0

    def accumulate(self, outputs: dict[str, ops.Field], outputs_properties: dict[str, model.FieldMetaData]) -> None:
        if not outputs:
            return
        for name, props in outputs_properties.items():
            if props.kind != model.FieldKind.TENDENCY:
                continue
            field = outputs[name]
            if (buffer := self._sums.get(name)) is None:
                buffer = self._sums[name] = gtx.zeros(field.domain, dtype=field.dtype)
            ops.arr(buffer)[...] += ops.arr(field)
