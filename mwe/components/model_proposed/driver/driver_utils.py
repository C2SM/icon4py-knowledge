import dataclasses
from collections.abc import Callable, Mapping
from typing import Any

from model_proposed.atmosphere.diffusion import diffusion
from model_proposed.atmosphere.dycore import solve_nonhydro as solve_nh
from model_proposed.atmosphere.subgrid_scale_physics.muphys import component as muphys_component
from model_proposed.atmosphere.subgrid_scale_physics.physics_driver import (
    physics_driver,
    physics_process,
    process_time_control,
)
from model_proposed.atmosphere.subgrid_scale_physics.surface import component as surface_component
from model_proposed.atmosphere.subgrid_scale_physics.tmx import component as tmx_component
from model_proposed.atmosphere.tracer_advection import tracer_advection
from model_proposed.common import component
from model_proposed.driver import driver_states
import ops


@dataclasses.dataclass
class Granules:
    diffusion: diffusion.Diffusion
    solve_nonhydro: solve_nh.SolveNonhydro
    tracer_advection: tracer_advection.Advection
    physics: physics_driver.PhysicsDriver | None


def initialize_granules(
    model_time_variables: driver_states.ModelTimeVariables, process_intervals: Mapping[str, int]
) -> Granules:
    def time_control(interval: int) -> process_time_control.ProcessTimeControl:
        return process_time_control.ProcessTimeControl(
            driver_dtime=model_time_variables.dtime,
            process_dtime=interval * model_time_variables.dtime,
            window_start=model_time_variables.simulation_start_datetime,
            window_end=ops.END,
        )

    available: dict[str, Callable[[], component.Component[Any, Any]]] = {
        "muphys": muphys_component.Muphys,
        "surface": surface_component.Surface,
        "tmx": tmx_component.Tmx,
    }
    processes = [
        physics_process.PhysicsProcess(
            component=available[name](), time_control=time_control(interval), sizes=ops.SIZES
        )
        for name, interval in process_intervals.items()
    ]
    physics_granule = (
        physics_driver.PhysicsDriver(processes, dtime=model_time_variables.dtime, sizes=ops.SIZES)
        if processes
        else None
    )
    return Granules(
        diffusion=diffusion.Diffusion(),
        solve_nonhydro=solve_nh.SolveNonhydro(),
        tracer_advection=tracer_advection.Advection(),
        physics=physics_granule,
    )
