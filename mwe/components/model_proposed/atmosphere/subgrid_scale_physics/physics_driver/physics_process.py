from __future__ import annotations

import dataclasses
from collections.abc import Callable, Mapping
import gt4py.next as gtx

from model_proposed.atmosphere.subgrid_scale_physics.physics_driver import physics_state, process_time_control
from model_proposed.common import component, quantity, state


# NOTE: temporary, replaced in part 02 (collect): a generic `TimeGatedComponent`, once the
# physics state goes.
@dataclasses.dataclass(eq=False)
class PhysicsProcess[I: state.State, O: state.State](component.Component[physics_state.PhysicsState, O]):
    """
    A component that gates its wrapped component by time control.

    Outside the window the `Tendency` leaves of the output are zeroed. Inside it the process
    computes (runs the wrapped component) or reuses the tendencies of its last compute.
    """

    Input = physics_state.PhysicsState
    Output: type[O] = dataclasses.field(init=False)

    component: component.Component[I, O]
    # NOTE: temporary, replaced in part 02 (collect): the process collects its component's
    # `Input` by quantity, and `collect_input` goes.
    collect_input: Callable[[physics_state.PhysicsState], I]
    time_control: process_time_control.ProcessTimeControl
    sizes: Mapping[gtx.Dimension, int]
    # NOTE: temporary, replaced in part 08 (updates): the cache holds the process's `Update`
    # state, the tendencies it contributes, instead of its whole `Output`.
    _cache: O | None = dataclasses.field(default=None, init=False)

    def __post_init__(self) -> None:
        self.Output = self.component.Output

    def run(self, input: physics_state.PhysicsState, output: O) -> O:
        if not self.time_control.is_in_window(input.step_start):
            for field_ in state.fields(output, kind=quantity.Tendency).values():
                field_.ndarray[...] = 0.0  # type: ignore[index]  # NDArrayObject declares no __setitem__
            return output
        if self.time_control.computes_at(input.step_start) or self._cache is None:
            # NOTE: temporary, replaced in part 02 (collect), see `collect_input`.
            self.component.run(self.collect_input(input), output)
            if self.time_control.skips_steps:
                if self._cache is None:
                    self._cache = state.allocate(self.component.Output, self.sizes)
                state.copy(output, self._cache, kind=quantity.Tendency)
        else:
            state.copy(self._cache, output, kind=quantity.Tendency)
        return output

