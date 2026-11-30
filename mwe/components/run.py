import dataclasses
import pathlib
from typing import Any, cast

import numpy as np

from model_current.common.states import data as state_data
from model_current.driver import driver as current
from model_proposed.driver import driver as proposed
import config
import ops

HERE = pathlib.Path(__file__).parent
COUNTED = ("compute_temperature", "edge_2_cell_vector_rbf_interpolation", "interpolate_to_half_levels")
CONFIGS: dict[str, config.Config] = {
    "example": config.load(HERE / "example.yaml"),
    "no_muphys": config.Config(output_variables=("air_temperature", "eastward_wind"), physics={"surface": 1, "tmx": 2}),
    "no_physics": config.Config(output_variables=("air_temperature",), physics={}),
    "no_output": config.Config(output_variables=(), physics={"muphys": 1, "surface": 1, "tmx": 2}),
    "prognostics": config.Config(
        output_variables=("normal_velocity", "air_density", "specific_humidity", "precipitation_flux"),
        physics={"muphys": 1},
    ),
    "dry": config.Config(output_variables=("air_density",), physics={}, ntracer=0),
}


# the config names output variables by CF standard name; model_current names the model
# state by its own dict keys, so the harness translates on the way in and out
ICON_KEY: dict[str, str] = {
    meta.standard_name: key
    for table in (
        state_data.PROGNOSTIC_CF_ATTRIBUTES,
        state_data.COMMON_TRACER_CF_ATTRIBUTES,
        state_data.DIAGNOSTIC_CF_ATTRIBUTES,
    )
    for key, meta in table.items()
}
STANDARD_NAME: dict[str, str] = {key: name for name, key in ICON_KEY.items()}


def _calls() -> dict[str, int]:
    return {name: ops.CALLS[name] for name in COUNTED}


def _dataset(records: list[tuple[Any, str, ops.Array]]) -> list[tuple[Any, str, ops.Array]]:
    # the two sides emit the variables of one output step in different orders
    return sorted(records, key=lambda record: (record[0], record[1]))


def run_current(run_config: config.Config) -> dict[str, Any]:
    ops.CALLS.clear()
    legacy_config = dataclasses.replace(
        run_config, output_variables=tuple(ICON_KEY.get(name, name) for name in run_config.output_variables)
    )
    ds, icon4py_driver = current.run_driver(legacy_config)
    now = ds.prognostics.current
    pair = ds.solve_nonhydro_diagnostic.normal_wind_advective_tendency
    result = {
        "rho": ops.arr(now.rho),
        "w": ops.arr(now.w),
        "vn": ops.arr(now.vn),
        "exner": ops.arr(now.exner),
        "theta_v": ops.arr(now.theta_v),
        **{tracer.name: ops.arr(tracer.field) for tracer in ds.tracers.current.active_fields()},
        "vn_traj": ops.arr(ds.prep_tracer_advection_prognostic.vn_traj),
        "mass_flx_me": ops.arr(ds.prep_tracer_advection_prognostic.mass_flx_me),
        "ddt_vn_apc.predictor": ops.arr(cast(ops.Field, pair.predictor)),
        "ddt_vn_apc.corrector": ops.arr(cast(ops.Field, pair.corrector)),
        "dataset": _dataset(
            [(time, STANDARD_NAME.get(key, key), array) for time, key, array in icon4py_driver.io_monitor.dataset]
        ),
        "calls": _calls(),
    }
    if icon4py_driver.granules.physics is not None:
        result |= {
            output.metadata.standard_name: ops.arr(output.field)
            for output in icon4py_driver.granules.physics.diagnostic_outputs()
        }
    return result


def run_proposed(run_config: config.Config) -> dict[str, Any]:
    ops.CALLS.clear()
    ds, icon4py_driver = proposed.run_driver(run_config)
    now = ds.prognostics.current
    pair = ds.dycore_diagnostics.normal_wind_advective_tendency
    result = {
        "rho": ops.arr(now.rho),
        "w": ops.arr(now.w),
        "vn": ops.arr(now.vn),
        "exner": ops.arr(now.exner),
        "theta_v": ops.arr(now.theta_v),
        **{
            name: ops.arr(tracer)
            for name in ("qv", "qc")
            if (tracer := getattr(ds.tracers.current, name)) is not None
        },
        "vn_traj": ops.arr(ds.prep_advection_prognostic.vn_traj),
        "mass_flx_me": ops.arr(ds.prep_advection_prognostic.mass_flx_me),
        "ddt_vn_apc.predictor": ops.arr(pair.predictor),
        "ddt_vn_apc.corrector": ops.arr(pair.corrector),
        "dataset": _dataset(icon4py_driver.io_monitor.dataset),
        "calls": _calls(),
    }
    if icon4py_driver.granules.physics is not None:
        result |= {name: ops.arr(f) for name, f in icon4py_driver.granules.physics.diagnostic_fields().items()}
    return result


def _records_agree(x: tuple[Any, ...], y: tuple[Any, ...]) -> bool:
    return x[:2] == y[:2] and bool(np.array_equal(x[2], y[2]))


def compare(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    if a.keys() != b.keys():
        return [f"keys: {sorted(a.keys() ^ b.keys())}"]
    if len(a["dataset"]) != len(b["dataset"]):
        return [f"dataset: {len(a['dataset'])} records against {len(b['dataset'])}"]
    bad = [name for name in a if name not in ("dataset", "calls") and not np.array_equal(a[name], b[name])]
    bad += [
        f"dataset[{i}]"
        for i, (x, y) in enumerate(zip(a["dataset"], b["dataset"], strict=True))
        if not _records_agree(x, y)
    ]
    return bad


if __name__ == "__main__":
    failed = False
    print(f"{'config':<11} {'side':<8} " + " ".join(f"{name:>{len(name)}}" for name in COUNTED))
    for label, run_config in CONFIGS.items():
        a, b = run_current(run_config), run_proposed(run_config)
        mismatches = compare(a, b)
        failed |= bool(mismatches)
        for side, result in (("current", a), ("proposed", b)):
            counts = " ".join(f"{result['calls'][name]:>{len(name)}}" for name in COUNTED)
            verdict = ("OK" if not mismatches else f"MISMATCH {mismatches}") if side == "proposed" else ""
            print(f"{label:<11} {side:<8} {counts}  {verdict}")
    raise SystemExit(1 if failed else 0)
