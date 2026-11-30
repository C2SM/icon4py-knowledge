import datetime
from typing import Any

from model_proposed.common import field
import ops


class IOMonitor:
    def __init__(self, *, variables: list[str]) -> None:
        self._variables = variables
        self.dataset: list[tuple[datetime.datetime, str, ops.Array]] = []

    def variables_at_capture_time(self) -> list[str]:
        return self._variables

    def store(self, state: dict[str, field.Field[Any, Any, Any]], model_time: datetime.datetime) -> None:
        for name, field_ in state.items():
            self.dataset.append((model_time, name, ops.arr(field_).copy()))
