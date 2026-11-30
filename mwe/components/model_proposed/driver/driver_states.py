import datetime
from typing import NamedTuple

import icon4py.model.common.utils as common_utils
from icon4py.model.common import type_alias as ta

from model_proposed.common import states


class DriverStates(NamedTuple):
    prep_advection_prognostic: states.PrepAdvection
    dycore_diagnostics: states.DycoreDiagnostics
    diagnostic: states.Diagnostics
    prognostics: common_utils.TimeStepPair[states.PrognosticState]
    tracers: common_utils.TimeStepPair[states.TracerState]


class ModelTimeVariables:
    def __init__(self, *, start: datetime.datetime, n_time_steps: int, dtime: float, ndyn_substeps: int) -> None:
        self.simulation_start_datetime = start
        self.simulation_current_datetime = start
        self.n_time_steps = n_time_steps
        self.dtime = datetime.timedelta(seconds=dtime)
        self.ndyn_substeps_var = ndyn_substeps

    @property
    def dtime_in_seconds(self) -> ta.wpfloat:
        return ta.wpfloat(self.dtime.total_seconds())

    @property
    def substep_timestep(self) -> ta.wpfloat:
        return ta.wpfloat(self.dtime_in_seconds / self.ndyn_substeps_var)

    def advance_simulation_datetime(self) -> None:
        self.simulation_current_datetime += self.dtime
