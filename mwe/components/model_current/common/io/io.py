import datetime

import ops


class IOMonitor:
    def __init__(self, *, variables: list[str]) -> None:
        self._variables = variables
        self.dataset: list[tuple[datetime.datetime, str, ops.Array]] = []

    def variables_at_capture_time(self) -> list[str]:
        return self._variables

    def store(self, state: dict[str, ops.Field], model_time: datetime.datetime) -> None:
        for name, field in state.items():
            self.dataset.append((model_time, name, ops.arr(field).copy()))
