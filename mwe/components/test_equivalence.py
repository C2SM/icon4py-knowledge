import pytest

import run

# model_current computes temperature and u on every physics step and for every output step
# that asks for them (the initial state too); theta_v on half levels once per substep.
EXPECTED_CALLS = {
    "example": (9, 9, 8),
    "no_muphys": (9, 9, 8),
    "no_physics": (5, 0, 8),
    "no_output": (4, 4, 8),
    "prognostics": (4, 4, 8),
    "dry": (0, 0, 8),
}
# model_proposed derives u for the physics only when a configured process reads it (tmx);
# temperature on every physics step, phy2dyn reads it
EXPECTED_PROPOSED_CALLS = EXPECTED_CALLS | {"prognostics": (4, 0, 8)}


def _counts(calls: dict[str, int]) -> tuple[int, ...]:
    return tuple(calls[name] for name in run.COUNTED)


@pytest.mark.parametrize("label", list(run.CONFIGS))
def test_current_and_proposed_agree(label: str) -> None:
    a, b = run.run_current(run.CONFIGS[label]), run.run_proposed(run.CONFIGS[label])
    assert run.compare(a, b) == []
    assert _counts(a["calls"]) == EXPECTED_CALLS[label]
    assert _counts(b["calls"]) == EXPECTED_PROPOSED_CALLS[label]
