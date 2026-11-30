import dataclasses
import datetime


@dataclasses.dataclass(frozen=True)
class ProcessTimeControl:
    interval: datetime.timedelta
    start_date: datetime.datetime
    end_date: datetime.datetime

    def is_in_window(self, simulation_current_datetime: datetime.datetime) -> bool:
        return self.start_date <= simulation_current_datetime < self.end_date

    def is_active(self, simulation_current_datetime: datetime.datetime) -> bool:
        if self.interval <= datetime.timedelta(0) or simulation_current_datetime < self.start_date:
            return False
        elapsed = simulation_current_datetime - self.start_date
        return elapsed % self.interval == datetime.timedelta(0)

    def validate_interval(self, dtime: datetime.timedelta) -> None:
        if self.interval <= datetime.timedelta(0):
            raise ValueError(f"time-control interval must be positive, got {self.interval}")
        if self.interval % dtime != datetime.timedelta(0):
            raise ValueError(f"time-control interval {self.interval} is not an integer multiple of {dtime}")
