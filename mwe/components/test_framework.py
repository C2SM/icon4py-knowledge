import dataclasses
from typing import Annotated

import gt4py.next as gtx
import icon4py.model.common.utils as common_utils
import numpy as np
import pytest
from gt4py.next.embedded import nd_array_field
from icon4py.model.common import dimension as dims

from model_proposed.common import component, derivation, field, place, quantity, state

SIZES = {dims.CellDim: 3, dims.KDim: 2}


class Pressure(quantity.Quantity, standard_name="air_pressure", units="Pa"):
    type CellK = field.Field[Pressure, place.CellK, field.WP]
    type CellKHalf = field.Field[Pressure, place.CellKHalf, field.VP]


class Salt(quantity.Quantity, units="1"):
    type Cell = field.Field[Salt, place.Cell, field.WP]


class TendencyOfPressure(quantity.Tendency, units="Pa s-1"):
    type CellK = field.Field[TendencyOfPressure, place.CellK, field.WP]


class Column(state.State):
    pressure: Pressure.CellK
    salt: Salt.Cell | None = None
    dtime: float


class Halve(component.Component["Halve.Input", "Halve.Output"]):
    class Input(state.State):
        pressure: Pressure.CellK

    class Output(state.State):
        pressure: Pressure.CellK

    def run(self, input: Input, output: Output) -> Output:
        output.pressure.ndarray[...] = 0.5 * input.pressure.ndarray  # type: ignore[index]  # NDArrayObject declares no __setitem__
        return output


def test_quantity_is_a_tag_with_metadata_and_places() -> None:
    assert Pressure.standard_name == "air_pressure"
    assert Pressure.units == "Pa"
    assert Pressure.places() == {place.CellK: field.WP, place.CellKHalf: field.VP}
    assert Salt.standard_name is None
    assert issubclass(TendencyOfPressure, quantity.Tendency)
    with pytest.raises(TypeError):
        Pressure()


def test_field_is_a_gt4py_field_tagged_by_its_quantity() -> None:
    plain = gtx.zeros({dims.CellDim: 3, dims.KDim: 2})
    p: Pressure.CellK = field.Field(Pressure, plain)
    assert isinstance(p, nd_array_field.NdArrayField)
    assert p.quantity is Pressure
    assert p.ndarray is plain.ndarray
    assert not isinstance(p + p, field.Field)


def test_state_lists_its_field_leaves_only() -> None:
    assert state.leaf_quantities(Column) == {"pressure": Pressure, "salt": Salt}
    column = Column(pressure=field.zeros(Pressure, place.CellK, field.WP, SIZES), dtime=1.0)
    assert list(state.fields(column)) == ["pressure"]
    with pytest.raises(dataclasses.FrozenInstanceError):
        column.dtime = 2.0  # type: ignore[misc]


def test_allocate_follows_the_declared_place() -> None:
    column = state.allocate(Column, SIZES, fill=lambda name, dims_: float(len(name)), dtime=1.0)
    assert column.pressure.ndarray.shape == (3, 2)
    assert column.salt is not None and np.all(np.asarray(column.salt.ndarray) == 4.0)
    assert state.allocate(Column, SIZES, only=(), dtime=1.0).salt is None


def test_copy_writes_the_matching_leaves_and_refuses_the_others() -> None:
    src = state.allocate(Column, SIZES, fill=lambda name, dims_: 2.0, dtime=1.0)
    dst = state.allocate(Column, SIZES, dtime=1.0)
    assert state.copy(src, dst) is dst
    assert np.all(np.asarray(dst.pressure.ndarray) == 2.0)
    with pytest.raises(ValueError):
        state.copy(src, state.allocate(Column, SIZES, only=(), dtime=1.0))


def test_component_writes_where_the_caller_says() -> None:
    pressure = field.zeros(Pressure, place.CellK, field.WP, SIZES)
    pressure.ndarray[...] = 8.0  # type: ignore[index]  # NDArrayObject declares no __setitem__
    given = state.allocate(Halve.Output, SIZES)
    assert Halve().run(Halve.Input(pressure=pressure), given) is given
    assert np.all(np.asarray(given.pressure.ndarray) == 4.0)


def test_copy_to_output_skips_a_shared_buffer() -> None:
    pressure = field.zeros(Pressure, place.CellK, field.WP, SIZES)
    pressure.ndarray[...] = 3.0  # type: ignore[index]  # NDArrayObject declares no __setitem__
    distinct = state.allocate(Halve.Output, SIZES)
    component.copy_to_output(Halve.Input(pressure=pressure), distinct)
    assert np.all(np.asarray(distinct.pressure.ndarray) == 3.0)
    component.copy_to_output(Halve.Input(pressure=pressure), Halve.Output(pressure=pressure))


def test_allocate_makes_one_field_per_pair_member() -> None:
    class Paired(state.State):
        tendency: common_utils.PredictorCorrectorPair[TendencyOfPressure.CellK]

    paired = state.allocate(Paired, SIZES)
    assert paired.tendency.predictor.quantity is TendencyOfPressure
    assert paired.tendency.predictor is not paired.tendency.corrector
    assert state.fields(paired) == {}


def test_a_place_the_quantity_does_not_declare_is_refused() -> None:
    with pytest.raises(state.InvalidDims):

        class AtEdges(state.State):
            pressure: field.Field[Pressure, place.EdgeK, field.WP]

    with pytest.raises(state.InvalidDims):

        class InVp(state.State):
            pressure: field.Field[Pressure, place.CellK, field.VP]


def test_collect_picks_leaves_by_quantity_and_place() -> None:
    pressure, salt = field.zeros(Pressure, place.CellK, field.WP, SIZES), field.zeros(Salt, place.Cell, field.WP, SIZES)
    column = Column(pressure=pressure, salt=salt, dtime=1.0)
    halve_input = Halve.Input(pressure=pressure)
    # from two states, the same buffer twice
    collected = state.collect(Column, halve_input, column, dtime=2.0)
    assert collected.pressure is pressure and collected.salt is salt and collected.dtime == 2.0
    # a keyword wins over the pool
    other = field.zeros(Pressure, place.CellK, field.WP, SIZES)
    assert state.collect(Halve.Input, column, pressure=other).pressure is other
    # an optional leaf without a source is None, a None leaf is not a source
    assert state.collect(Column, halve_input, dtime=1.0).salt is None
    assert state.collect(Column, Column(pressure=pressure, dtime=1.0), column, dtime=1.0).salt is salt
    with pytest.raises(state.MissingInput):
        state.collect(Halve.Input)
    with pytest.raises(state.AmbiguousSource):
        state.collect(Halve.Input, column, Halve.Input(pressure=other))

    class HalfLevels(state.State):
        pressure: Pressure.CellKHalf

    # the same quantity at another place is another source
    half = field.zeros(Pressure, place.CellKHalf, field.VP, {**SIZES, dims.KHalfDim: 3})
    assert state.collect(HalfLevels, column, HalfLevels(pressure=half)).pressure is half


# what mypy checks: a quantity mismatch is a type error. Each
# ignore below is required (strict mode reports an unused one), so the suite
# type-checking is the test.
def static_checks(pressure: Pressure.CellK, half: Pressure.CellKHalf, salt: Salt.Cell) -> None:
    wrong: Pressure.CellK = salt  # type: ignore[assignment]
    wrong = half  # type: ignore[assignment]
    other_place: field.Field[Pressure, place.CellKHalf, field.WP] = pressure  # type: ignore[assignment]
    other_precision: field.Field[Pressure, place.CellK, field.VP] = pressure  # type: ignore[assignment]
    Halve.Input(pressure=salt)  # type: ignore[arg-type]
    Halve().run(Halve.Input(pressure=pressure), Column(pressure=pressure, dtime=1.0))  # type: ignore[arg-type]
    Halve.Input(pressure=pressure)
    del wrong, other_place, other_precision


def test_a_recipe_derives_into_the_callers_buffers() -> None:
    from model_proposed.common import recipes, states

    import ops

    prognostics = state.allocate(states.PrognosticState, ops.SIZES, fill=lambda name, dims_: 2.0)
    diagnostics = state.allocate(states.Diagnostics, ops.SIZES)
    recipe = recipes.TemperatureFromThetaExner()
    output = state.collect(recipe.Output, diagnostics)
    assert recipe.run(state.collect(recipe.Input, prognostics), output) is output
    assert output.temperature is diagnostics.temperature
    assert np.all(np.asarray(diagnostics.temperature.ndarray) == 4.0)


class Density(quantity.Quantity, units="kg m-3"):
    type CellK = field.Field[Density, place.CellK, field.WP]


class PressureFromDensity(component.Component["PressureFromDensity.Input", "PressureFromDensity.Output"]):
    class Input(state.State):
        density: Density.CellK

    class Output(state.State):
        pressure: Pressure.CellK

    def run(self, input: Input, output: Output) -> Output:
        output.pressure.ndarray[...] = 2.0 * input.density.ndarray  # type: ignore[index]  # NDArrayObject declares no __setitem__
        return output


class PressureFromDensityAgain(PressureFromDensity): ...


class HalveDerived(component.Component["HalveDerived.Input", "HalveDerived.Output"]):
    class Input(state.State):
        pressure: Annotated[Pressure.CellK, state.derived_by(PressureFromDensity)]

    class Output(state.State):
        pressure: Pressure.CellK

    def run(self, input: Input, output: Output) -> Output:
        output.pressure.ndarray[...] = 0.5 * input.pressure.ndarray  # type: ignore[index]  # NDArrayObject declares no __setitem__
        return output


class ReadsAnother(component.Component["ReadsAnother.Input", state.Empty]):
    class Input(state.State):
        pressure: Annotated[Pressure.CellK, state.derived_by(PressureFromDensityAgain)]

    Output = state.Empty

    def run(self, input: Input, output: state.Empty) -> state.Empty:
        return output


class ReadsWrong(component.Component["ReadsWrong.Input", state.Empty]):
    class Input(state.State):
        salt: Annotated[Salt.Cell, state.derived_by(PressureFromDensity)]

    Output = state.Empty

    def run(self, input: Input, output: state.Empty) -> state.Empty:
        return output


def test_derived_by_is_annotated_metadata_on_the_declaration() -> None:
    ((quantity_, place_, source),) = state.sources(HalveDerived.Input).values()
    assert (quantity_, place_, source.recipe) == (Pressure, place.CellK, PressureFromDensity)
    with pytest.raises(TypeError):
        HalveDerived.Input()  # type: ignore[call-arg]


def test_resolve_allocates_the_providers_and_provide_runs_them() -> None:
    resolution = derivation.resolve([HalveDerived()], SIZES)
    assert [type(p) for p in resolution.providers] == [PressureFromDensity]

    class Densities(state.State):
        density: Density.CellK

    densities = state.allocate(Densities, SIZES, fill=lambda name, dims_: 3.0)
    output = state.allocate(HalveDerived.Output, SIZES)
    HalveDerived().run(state.collect(HalveDerived.Input, *resolution.provide(densities)), output)
    assert np.all(np.asarray(output.pressure.ndarray) == 3.0)


def test_resolve_refuses_an_inconsistent_derivation() -> None:
    with pytest.raises(derivation.InconsistentDerivation, match="couples its processes sequentially"):
        derivation.resolve(
            [HalveDerived(), ReadsAnother()], SIZES, coupling="the physics couples its processes sequentially"
        )
    with pytest.raises(derivation.InconsistentDerivation, match="does not produce"):
        derivation.resolve([ReadsWrong()], SIZES)


class DensityFromPressure(component.Component["DensityFromPressure.Input", "DensityFromPressure.Output"]):
    class Input(state.State):
        pressure: "Annotated[Pressure.CellK, state.derived_by(PressureFromDerivedDensity)]"

    class Output(state.State):
        density: Density.CellK

    def run(self, input: Input, output: Output) -> Output:
        return output


class PressureFromDerivedDensity(
    component.Component["PressureFromDerivedDensity.Input", "PressureFromDerivedDensity.Output"]
):
    class Input(state.State):
        density: Annotated[Density.CellK, state.derived_by(DensityFromPressure)]

    class Output(state.State):
        pressure: Pressure.CellK

    def run(self, input: Input, output: Output) -> Output:
        return output


def test_resolve_refuses_a_cycle() -> None:
    with pytest.raises(derivation.InconsistentDerivation, match="cycle"):
        derivation.resolve([PressureFromDerivedDensity()], SIZES)
