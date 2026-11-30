"""Per-process time control for the physics driver."""

from __future__ import annotations

import dataclasses
import datetime


@dataclasses.dataclass(frozen=True)
class ProcessTimeControl:
    driver_dtime: datetime.timedelta
    process_dtime: datetime.timedelta
    window_start: datetime.datetime
    window_end: datetime.datetime

    def __post_init__(self) -> None:
        if self.process_dtime <= datetime.timedelta(0) or self.process_dtime % self.driver_dtime:
            raise ValueError(
                f"Time-control 'process_dtime' {self.process_dtime} must be a positive "
                f"multiple of 'driver_dtime' {self.driver_dtime}."
            )

    @property
    def skips_steps(self) -> bool:
        return self.process_dtime > self.driver_dtime

    def is_in_window(self, driver_step_start: datetime.datetime) -> bool:
        return self.window_start <= driver_step_start < self.window_end

    def computes_at(self, driver_step_start: datetime.datetime) -> bool:
        if driver_step_start < self.window_start:
            return False
        elapsed = driver_step_start - self.window_start
        return elapsed % self.process_dtime == datetime.timedelta(0)
