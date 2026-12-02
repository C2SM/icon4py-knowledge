# Components MWE: design, one section per part

Minimal working example comparing today's component and state shape in icon4py
(`model_current`) with the `State`/`Component` design (`model_proposed`). The
design is built as a stack: each part is one branch and one PR on top of the
previous one, each section below is that PR's body. Every part keeps both
models bit-exact on the config matrix of `run.py`.

## Goal

- same quantities, same scalars, same arithmetic, same loop, same output; the
  only thing that differs is how components declare, receive and return data;
- `model_current` is a faithful trimmed copy of icon4py: real module paths, real
  class, method, attribute, argument and dict-key names;
- both models read `example.yaml`; `run.py` asserts equality over a config
  matrix and counts how often each side computes `temperature`, `u` and
  `theta_v` on half levels;
- both models pass `mypy --strict`.

Out of scope: real physics, real grids, halo exchange, restart, IO cadence
beyond "every step", sequential physics coupling, py2fgen, pint units, the
Fortran name table.

## Scope

### Quantities

| quantity      | dims        | role                                                      |
|---------------|-------------|-----------------------------------------------------------|
| `vn`          | Edge, K     | prognostic, now/next pair, swapped per dynamics substep   |
| `w`           | Cell, K     | prognostic, same pair                                     |
| `rho`         | Cell, K     | prognostic, same pair                                     |
| `exner`       | Cell, K     | prognostic, same pair                                     |
| `theta_v`     | Cell, K     | prognostic, same pair                                     |
| `theta_v_ic`  | Cell, KHalf | `theta_v` on half levels, read by the dycore (`theta_v_at_cells_on_half_levels` in icon4py) |
| `qv`          | Cell, K     | tracer, now/next pair, swapped once per time step         |
| `mass_flx_me` | Edge, K     | summed over the substeps by the dycore, read by tracer advection |
| `temperature` | Cell, K     | derived from `theta_v`, `exner`; read by physics and IO   |
| `u`           | Cell, K     | derived from `vn`; read by tmx and IO                     |
| `pflx`        | Cell        | muphys precipitation diagnostic                           |
| `ddt_vn_apc`  | Edge, K     | vn advective tendency, predictor/corrector pair in the dycore |

Tendencies: `tend_temperature` (muphys, tmx), `tend_qv` (muphys), `tend_u`
(tmx). Scalars: `dtime`, `substep_dtime`, `ndyn_substeps`, `step_index`,
`simulation_time`, `at_first_substep`. Process cadences come from the config
(`example.yaml`: muphys every step, tmx every 2).

### Grid, data, operations

4 cells, 6 edges, 3 levels (4 half levels). Fields are gt4py fields
(`gtx.zeros`), arithmetic in place on `.ndarray`, edge/cell transfers are
slices. Initial data is deterministic and distinct per quantity, so ordering
mistakes change the numbers. `ops.py` has one short function per "stencil",
named after the icon4py program it stands in for (`dycore_step`,
`interpolate_to_half_levels`, `compute_advection_in_horizontal_momentum`,
`diffuse`, `advect`, `compute_temperature`,
`edge_2_cell_vector_rbf_interpolation`, `muphys`, `tmx`,
`update_exner_and_theta_v`, `compute_vn_from_uv`), shared by both models, with a
call counter.

### Time loop (identical in both models)

Per time step: `ndyn_substeps` dycore substeps (predictor tendency on the first,
pair swap on the others; `theta_v` to half levels; `dycore_step(now, next)`;
swap the prognostic pair unless last), diffusion in place on `next`, tracer
advection `now` to `next`, physics on `next` (derive `temperature` and `u`;
each process at its cadence, its last output reused in between; summed
tendencies applied once: `qv += dt tend_qv`, `temperature += dt
tend_temperature` then `update_exner_and_theta_v`, `vn += dt
compute_vn_from_uv(tend_u)`), swap both pairs, output the configured variables
from `now` with `temperature` and `u` recomputed. 4 steps, 2 substeps, five
configs: `example.yaml`; tmx only; no physics; no output; two prognostics out,
one of them without a CF name.

## `model_current`

A trimmed copy of icon4py, not a paraphrase: `main` for driver, states, dycore,
diffusion, tracer advection, IO; PR C2SM/icon4py#1436 (`physics_driver_tmx`) for
the physics driver, `EntryState`, `TendencyAccumulators`, `ApplyToPrognostic`,
`DiagnosticsStore`, the muphys and tmx components with their
`inputs_properties`/`outputs_properties` metadata dicts and the per-process
`as_component_input` adapters. 674 non-blank lines in 28 modules.

## 01 Typed states and components

**Problem.** A component in icon4py today receives `dict[str, DataField]` and
returns one. Which keys it needs and produces is in a side table of
`FieldMetaData`, and nothing checks that the driver's `as_component_input`
agrees with it. A field is a `gtx.Field` to mypy: passing `theta_v` where `vn`
is expected is not a type error.

**Adds.** `model_proposed/common/framework.py`, 146 lines, four things and a
pair:

- `Quantity`: a type-level tag, one subclass per quantity, never instantiated.
  `dims`, `units`, CF `standard_name` where the CF table has one, optional
  `long_name`, all on the class. One tag per quantity at one place on the
  grid, the way icon4py names `theta_v_at_cells_on_half_levels` today:
  `ThetaVOnCellK`, `ThetaVOnCellKHalf`. Tendencies are tags of their own under
  a `Tendency` marker base (icon4py's `FieldKind.TENDENCY`), units written by
  hand.
- `Field[Q]`: a two-slot wrapper, the tag and the gt4py field. The tag is a
  phantom type parameter: `Field[VnOnEdgeK]` and `Field[ThetaVOnCellK]` are
  different types to mypy, the same array to gt4py. Invariant, so
  `(Field[Q], Field[Q])` means the same quantity twice. Stencils get `.data`.
- `State`: a frozen, keyword-only dataclass of typed leaves;
  `declarations()` reads the `Field` leaves back (name, quantity). Plain leaves
  (`dtime: float`) are ordinary fields. `allocate(State, sizes)` makes the
  buffers from the declarations.
- `Component`: `Input`, `Output`, and `run(inputs, outputs=None) -> Output`,
  the only method a component implements. `output = c.run(inputs)` writes
  into the component's own buffers (`cached_output`), allocated once on first use;
  `c.run(inputs, outputs=view)` writes where the caller says, numpy `out=`
  style. Either way `run` returns the output. Whether `outputs` may alias the
  inputs is the component's business (diffusion and the physics update tolerate it, the
  dycore needs distinct now/next); nothing checks it in this part.
- `TimeStepPair` / `PredictorCorrectorPair`: icon4py's pairs typed
  (`common_utils.PredictorCorrectorPair[...].predictor` is `Any` to mypy),
  `current` renamed `now`.

The composers are hand-written, one-to-one with `model_current` in structure.
`PhysicsDriver.run` is icon4py's five steps, four of them private methods of
the one class and the process loop inline, where icon4py has them on
`EntryState`, `TendencyAccumulators` and `ApplyToPrognostic`: `_diagnose`
derives `temperature` and `u` with two `ops` calls into a driver-owned
`Diagnostics` state and returns an `EntryState` over them and the prognostics;
`_zero_accumulators`; `_accumulate` sums every `Tendency` leaf of a process's
output by output name into driver-owned accumulators; `_apply` is
`ApplyToPrognostic` writing `out` views. Each process picks its `Input` from
the `EntryState` with a hand-written `collect_input`, the typed
`as_component_input`; `bind` ties a component's `run` to its `collect_input`
in one expression, so pairing tmx's with muphys's is a type error. The later
parts take these methods apart: 02 drops the `EntryState`, 04 rewrites the
body of `_diagnose` with recipes, 05 removes `_diagnose`, 07 rekeys
`_accumulate` and `_apply` by quantity, 08 removes the other three.
`Icon4pyDriver` constructs every `Input` and `Output` view by keyword and
passes `now` in and `next` out. IO declares everything it can write and the
config selects by CF `standard_name`, or by class name where there is none
(`VnOnEdgeK`). No collection by identity, no registry, no derived-quantity
recipes, no tendency links, no checks beyond what mypy does.

Where this part departs from `model_current`: process cadence counts steps
instead of datetimes; `pflx` is owned by muphys, there is no
`DiagnosticsStore`; muphys's input `te` is `temperature`; the dycore owns
`theta_v_ic` and the `ddt_vn_apc` pair and swaps it in `run` from
`at_first_substep` (icon4py keeps both in the driver's
`DiagnosticStateNonHydro` and swaps in the driver, so the swap condition is
written three times: driver, dycore, test; nobody else reads them);
`mass_flx_me` is a running sum over the substeps and is declared on the
dycore's `Input` and `Output`, the driver passes one buffer on both sides.

Three details of the physics driver, since they read as detours. `bind`: with
no `collect` until 02, each process builds its `Input` from the `EntryState`
through its own `collect_input`, and the driver iterates a config-chosen list
through the `fw.Component` base, where `run` is `Any -> Any`, so
`muphys.run(tmx.collect_input(entry))` would pass mypy; `bind` checks the
pairing once, at the `PROCESSES` table, and erases it to a `Step`.
`Icon4pyDriver` needs nothing of the kind because it names each child by its
class. The cost is that the component instance is hidden in the closure, so
the accumulators are allocated lazily by output name rather than from the
processes' declarations. `PhysicsProcess` is icon4py's minus `state`: a name,
the step and its cadence; the cadence belongs to the composer, since the same
component may run at another interval elsewhere. `self.process_outputs` is
icon4py's `_recycle_cache`: a process runs when it is active or has never run,
otherwise its last output, a reference to its own buffers, is accumulated
again.

**Costs.** Every `Input`/`Output` view is spelled out by keyword at the call
site (`driver.py` is 104 lines against 258 in `model_current/driver/`), and
every stencil call reads `.data`. Calls through the `fw.Component` base are
untyped (`run(inputs: Any, outputs: Any)`); only calls on a concrete class are
checked. `_apply` is a method, not a `Component`: which tendencies it reads
depends on the configured processes, and a `State` has no optional leaf.
`model_proposed` is 584 non-blank lines against 674 for
`model_current`, the physics driver 133 against 133. Call counts are those of
`model_current`: `temperature` and `u` computed twice per step (physics and
IO), `theta_v` on half levels once per substep, 8/8/8 in every row of
`run.py`.

**Checks.** `run.py` (five configs, bit-exact); `test_equivalence.py` (the same
matrix as pytest, with the call counts); `test_framework.py` (6 unit tests and
`static_checks`, a block of quantity mismatches under `# type: ignore` that
mypy must flag: strict mode reports an unused ignore); `mypy --strict` on 61
files; `ruff check`.

## 02 Collect

**Problem.** Every view is spelled out by keyword at the call site: nine lines
for the dycore's `Input` in the driver, a `collect_input` function per physics
process plus `bind` to pair it with the right component, and an `EntryState`
whose only job is to hold the pool the processes pick from. A leaf renamed in
a `State` means editing every call site, and the same wiring is written once
per consumer.

**Adds.** `collect(cls, *states, **plain)`: one leaf per `Field` declaration
of `cls`, picked from the given states by quantity; plain leaves by keyword,
and a field given by keyword wins over the pool. Pointer selection only, never
computes. `MissingInput` names the leaf and the quantity; `AmbiguousSource`
fires when two different buffers of one quantity are in the pool (the same
buffer twice is fine). Composers now pass states, not leaves:

```python
self.solve_nonhydro.run(
    fw.collect(SolveNonhydro.Input, now, self.prep_advection, substep_dtime=..., ...),
    outputs=fw.collect(SolveNonhydro.Output, next, self.prep_advection),
)
```

and the physics driver runs each process on `fw.collect(component.Input,
input, diagnostics)`, `diagnostics` being the `Diagnostics` state `_diagnose`
fills and returns. `EntryState`, `collect_input` and `bind` are gone; the
process/collect pairing they had to check by hand no longer exists.
`PhysicsProcess` holds the component in place of the step, and `self.process_outputs`
is keyed by it, so the process name, whose only use was that key, goes too.
`Diagnostics` moves next to `PrognosticState` in `common/states.py`, and the
driver allocates one too, for output, in place of two bare fields. This is the
first mechanism that builds a component's view by quantity identity: a
quantity is found wherever it is, by what it is, not by the name of the
attribute that holds it.

**Costs.** Framework 175 lines (+29). `model_proposed` 554 (-30): `driver.py`
73 (was 104), `physics_driver.py` 105 (was 116), `physics_state.py` gone. A
pool with two buffers of one quantity cannot be collected from, by design: the
driver keeps `now` and `next` in separate calls, and a view over a bare field
is still built by keyword (`Halve.Input(pressure=...)` in the tests; the
composers have none left). Wiring errors at a composer call site move from
mypy to runtime (`MissingInput`, the dataclass's `TypeError` for a plain
leaf). Scalars stay plain leaves, passed by keyword, rather than tagged
quantities; the aliasing guard once planned for this part comes with the
composer verb in 09. Counts unchanged, 8/8/8.

**Checks.** As 01, plus `test_collect_picks_leaves_by_quantity` (pick from two
states, the same buffer twice, keyword wins, `MissingInput`,
`AmbiguousSource`).

## 03 Dims

**Problem.** With one tag per quantity and place, `ThetaVOnCellK` and
`ThetaVOnCellKHalf` are two unrelated quantities: a CF name is written twice
or left off one, a tendency would exist per place, the config names the place
in the name (`VnOnEdgeK`), and the place is checked nowhere: gt4py's
`CellKField` and `CellKHalfField` are one type to mypy, because
dims are runtime objects.

**Adds.** `Dims`, a second kind of tag: a place on the grid with its gt4py
dimensions, six of them (`Cell`, `CellK`, `CellKHalf`, `Edge`, `EdgeK`,
`EdgeKHalf`). `Field[Q, D]` takes both tags. A quantity declares the places it
lives at as nested aliases,

```python
class ThetaV(fw.Quantity, units="K"):
    type CellK = fw.Field[ThetaV, fw.CellK]
    type CellKHalf = fw.Field[ThetaV, fw.CellKHalf]
```

and a component writes `theta_v: qty.ThetaV.CellK`. `Decl` carries `dims`. A
place the quantity does not declare is refused where the `State` class is
defined (`InvalidDims`; to mypy `fw.Field[ThetaV, fw.EdgeK]` is a
valid type). `zeros(quantity, dims, sizes)`. A place mismatch between two
declared places is a type error (`static_checks`), which gt4py cannot give
today. The config says `Vn`, not `VnOnEdgeK`. `collect` keys its pool by
`(quantity, dims)` (`Decl.key`) and names a leaf by its quantity, with the
place appended where the quantity lives at more than one (`ThetaV@CellK`).

**Costs.** Framework 210 lines (+35). `model_proposed` 599 (+45).
`quantities.py` 38 (+9): a tag is two lines, the alias line per place is its
declaration of where it lives. `Field` takes three arguments. Counts
unchanged, 8/8/8. `places()` reads the class body; nothing else is automated.

**Checks.** As 02, with four tests renamed for the place
(`test_quantity_is_a_tag_with_metadata_and_places`,
`test_field_keeps_its_quantity_and_place`,
`test_allocate_follows_the_declared_place`,
`test_collect_picks_leaves_by_quantity_and_place`, the last now picking by
place too), plus `test_a_place_the_quantity_does_not_declare_is_refused` and
the place mismatch line in `static_checks`.

## 04 Recipes

**Problem.** A derived quantity is computed wherever someone needs it:
`temperature` and `u` in `PhysicsDriver._diagnose` for physics and again in
`Icon4pyDriver._store_output` for output (`EntryState.diagnose_from` and
`DiagnosticsComputer` in icon4py), `theta_v_ic` inside the dycore, `ddt_vn`
from `tend_u` inside `_apply`. Each site allocates its own buffer and names
the stencil; what is derived from what is in the argument order of an `ops`
call. A new consumer of `u` has to know the stencil's name and allocate.

**Adds.** `Recipe`, an empty subclass of `Component`: a derivation declared
like any component, `Input`, `Output`, `run`, owning its result. `recipes.py`
(56 lines): `TemperatureFromThetaExner`, `UFromVn`, `ThetaVToHalfLevels`,
`VnTendencyFromUTendency`, and `ExnerThetaFromTemperature`, a plain
`Component`: its outputs are among its inputs, it updates rather than derives.
`Recipe` is a name only, nothing reads it until a later part. One module for
the whole model: a consumer picks a recipe, runs it on a collected view and
reads `.temperature` off the result instead of writing a stencil call and a
buffer. The drivers still decide when. `PhysicsDriver._diagnose` runs the two
diagnostics recipes and returns their outputs, the processes collect from
those and the driver's `Input`; `_apply` collects the EOS input the same way
and swaps in the incremented temperature. `Icon4pyDriver` runs
`ThetaVToHalfLevels` before each dycore substep and the two diagnostics before
each output; the dycore's `Input` names `theta_v_ic` instead of computing it.
The `Diagnostics` state of 02 is gone, the recipes own the buffers.

**Costs.** Framework 219 lines (+9), the `Recipe` base. `model_proposed` 669
(+70): `recipes.py` 56, and a recipe call is longer than the `ops` call it
replaces. Two views over bare fields are built by keyword in `_apply`:
`dataclasses.replace(eos_input, temperature=self._new_te)` and
`VnTendencyFromUTendency.Input(tend_u=...)` on the accumulator. `temperature`
is still computed twice per step, since physics reads it before its update and
output after; counts unchanged, 8/8/8. Nothing checks that two consumers
derive a quantity the same way; later part.

**Checks.** As 03, plus `test_recipe_is_a_component_that_owns_its_result`.

## 05 Derived inputs

**on hold**: the same buffer ownership question as 04, and `Decl.source` needs a new home since C2SM/icon4py#1510 removed `Decl`.

**Problem.** The composer knows which recipes its children need and calls them
by hand: the physics driver instantiates `TemperatureFromThetaExner` and
`UFromVn` whether or not a configured process reads them, the driver does the
same for IO and runs `ThetaVToHalfLevels` for the dycore by hand, and a
process that starts reading a new diagnostic needs a matching line in its
composer. Who needs what is written in two places.

**Adds.** `Source`, a leaf default that says where a value comes from when the
composer does not put it in the pool, and `derived_by(Recipe)`: `temperature:
qty.Temperature.CellK = fw.derived_by(recipes.TemperatureFromThetaExner)` on
muphys, tmx and IO, `u` on tmx and IO, `theta_v_ic` on the dycore.
`Decl.source`; a hand-built `State` cannot carry a source (`UnresolvedInput`).
`resolve(children, sizes) -> Resolution`: the recipes the children name, one
instance each, dependency-ordered, one recipe per quantity at a place
(`InconsistentDerivation` for two recipes on one key, a recipe named on a leaf
it does not produce, or a cycle). `Resolution.provide(*supplied)` runs them
all once, eagerly, and the composer collects its children from the supplied
and the produced states. Three resolutions: dycore, physics, IO.
`PhysicsDriver._diagnose` is gone, the resolution provides what it derived. In
this part a derived leaf is always derived: a supplied state carrying it as
well is `AmbiguousSource`, and a keyword wins in `collect` while the provider
still runs; "supplied wins" comes with the plan in 09.

**Costs.** Framework 291 lines (+72). The composers lose their diagnostic
recipe instances, `_apply` keeps the two it runs itself (`physics_driver.py`
104, was 112; `driver.py` 75, was 78). Providers run once per pass whatever
the children's cadence: `u` is derived for tmx on every physics step, active
or not. Counts now follow the config, since a quantity is derived on a pass
only when a component in it declares it: 8/8/8 for the example and tmx-only,
4/4/8 without physics, 8/4/8 for the prognostics config (muphys alone never
asks for `u`). IO still declares all seven leaves whatever the config asks, so
without output it stays 8/8/8; 06 fixes that. `model_current` computes 8/8/8
in every row.

**Checks.** As 04, plus `test_derived_by_is_a_source_on_the_declaration_only`,
`test_resolve_orders_the_providers_and_provide_runs_them`,
`test_resolve_refuses_an_inconsistent_derivation`,
`test_resolve_refuses_a_cycle`, and the per-config counts in
`test_equivalence.py`.

## 06 IO from the config

**on hold**: the output on icon4py main was reworked by C2SM/icon4py#1523; to revisit after 02.

**Problem.** IO declares a fixed `Input` of everything it could write and the
config filters it: adding an output variable means editing IO's `Input`, IO
reads seven leaves to write two, and since 05 it has `temperature` and `u`
derived at every output step whether or not the config asks. The config
vocabulary (CF names, class names) is resolved by scanning that `Input`.

**Adds.** `REGISTRY`: every quantity tag registers when defined; a repeated
class name or a repeated CF `standard_name` is `DuplicateQuantity`.
`lookup(key)` by either name, among the quantities that live somewhere
(`UnknownQuantity` at init for a typo in the config). `state_type(name,
leaves, sources)` builds a `State` class at runtime, with a `Source` per leaf
where given. IO's `Input` is built per instance from the config, one leaf per
requested variable at the quantity's first declared place, plus the time; its
derived leaves come through a `DERIVED` table (quantity to source), since a
leaf built from the config cannot carry a default. The driver resolves and
collects it like any other view.

**Costs.** Framework 317 lines (+26). `model_proposed` 767 (+32), `io.py` 38
(was 32). A per-instance `Input` is opaque to mypy: the driver passes
`self.io_monitor.Input` and IO reads its leaves with `getattr`; the
class-level `IOMonitor.Input` is `Empty`. A configured variable that `lookup`
knows but no state the driver passes carries (`specific_humidity`) fails at
the first output step with `MissingInput`, as `model_current` fails late too;
05 failed at init. Counts: IO now derives only what the config asks, 4/0/8
without physics (IO's temperature only), 4/4/8 without output, 4/0/8 for the
prognostics config, 8/8/8 for the example and tmx-only.

**Checks.** As 05, plus `test_lookup_by_standard_name_or_class_name` (with
`DuplicateQuantity`), `test_state_type_builds_a_collectable_state` (with a
source too), and the new per-config counts in `test_equivalence.py`.

## 07 Tendencies

**on hold**: the accumulators are keyed for the parallel update, and the physics on icon4py main is sequential (C2SM/icon4py#1526).

**Problem.** A tendency is a quantity declared by hand: four tags with their
units typed in (`TendencyOfTemperature`, `K s-1`) and nothing linking
`TendencyOfTemperature` to `Temperature`. The physics driver sums tendencies
by output name, so muphys's `tend_temperature` and tmx's `tend_temperature`
add up because both authors typed the same name, and `_apply` knows by name
which prognostic each sum lands on, as `ApplyToPrognostic` does. icon4py's
`tendency_of(...)` in `states/data.py` derives the metadata, but the link is
gone once the dict is built.

**Adds.** `TendencyOf[Q]`, a quantity derived from its parent:
`fw.Tendency[qty.Temperature, fw.CellK]` names it in a type,
`tendency_of(qty.Temperature)` is the one class behind it at runtime,
memoized, with the parent's places, its units per second, the CF
`tendency_of_` name where the parent has one, and `parent`. `declarations()`
resolves the alias to that class. `_accumulate` keys the accumulators by
`(parent, dims)` instead of output name, and `_apply` reads the sum for `(Qv,
CellK)`: two processes' temperature tendencies add up because both are
tendencies of `Temperature` at `CellK`. Still by hand: where each sum lands is
written in `_apply`.

**Costs.** Framework 353 lines (+36). `model_proposed` 792 (+25),
`quantities.py` 25 (-13): the four hand-written tendency tags and the marker
base are gone. A tendency leaf is `fw.Tendency[qty.U, fw.CellK]`, one
subscription longer than `qty.U.CellK`. Counts unchanged from 06.

**Checks.** As 06, plus `test_tendency_of_derives_one_class_per_parent`,
`test_a_tendency_leaf_declares_the_derived_quantity`, and two tendency lines
in `static_checks`.

## 08 Updates declared on the process

**on hold**: designed for the parallel update, and the physics on icon4py main is sequential (C2SM/icon4py#1526).

**Problem.** A process emits tendencies and the composer knows what to do with
them: `_apply` says by hand that the qv sum lands on qv, that the temperature
sum lands on the derived temperature and is followed by the exner/theta_v
update, that the u sum becomes a vn tendency. Reading muphys tells you what it
computes, not what it changes; adding a process with a new tendency means a
new branch in the composer, as in icon4py's `ApplyToPrognostic`. The
accumulators are a dict the composer keys by hand.

**Adds.** `Process`, a `Component` with an `Update` block declaring where its
tendencies land, each leaf a leaf of the quantity itself: `temperature:
qty.Temperature.CellK = fw.from_tendency()`, temperature gets dt times the
process's own tendency of it; `from_tendency(Recipe)`, dt times the tendency a
recipe derives from the process's outputs (tmx's u tendency becomes a vn
tendency through `VnTendencyFromUTendency`); `after_increments(Hook)`, the
component that rewrites the leaf once all tendencies are applied
(`ExnerThetaFromTemperature` on `theta_v` and `exner`).
`Process.accumulate(into, output, *computed)` sums the raw tendencies, the one
thing a process may override. `updates(processes, sizes, input=, output=,
provided=)` reads the blocks once at composite init and checks them: every
tendency lands somewhere (`UnappliedTendency`); a recipe produces the tendency
it is named for and reads only what is there; a hook writes the leaf it hangs
on, one hook per leaf; a quantity a tendency lands on comes in as a composite
input or a provider output, and when it is not a composite output some hook
must read it, or the update would be lost (`UnappliedIncrement`); every
composite output is an input, updated or hook-written. It returns the summed
tendencies, one leaf per quantity at a place, the tendency recipes per process
and the hooks, once each. `Updates.update(input, output, dt, *produced)` is
`out = in + dt * sum` leaf by leaf, dt applied once as `ApplyToPrognostic`
does, in place where the composer aliased, in the provider's buffer for a
quantity the composite does not output (temperature), the rest carried; then
the hooks, once. `_zero_accumulators`, `_accumulate` and `_apply` are gone
from the physics driver, the last of the four methods 01 named.

Known bug, not fixed: when `output` is not aliased to `input`, the hooks read
stale values. The carry skips the hook-written leaves (`exner`, `theta_v`), and
the hooks collect their `Input` from `output` (framework.py:539, :547), so
`ExnerThetaFromTemperature` reads whatever the `exner` and `theta_v` buffers of
`output` held before the call. `run.py` always aliases, so no test sees it. Fix:
collect the hooks' input leaves that are not updated from `input`, or carry
every leaf before the hooks run.

Parallel update is the composer's schedule: tendencies summed over processes,
applied once, hooks once (`theta_v, exner <- EOS(T + dt sum(tend_T))`, as
`ApplyToPrognostic` does; the EOS is nonlinear, so per-process application
would differ). A sequential schedule would apply and hook per process with the
same declarations; not built. For vn the sum is of the derived tendencies, `dt
sum(P(tend_u))`, where `ApplyToPrognostic` computes `dt P(sum(tend_u))`: the
same for one process, equal up to rounding for more, since `P` is linear.

**Costs.** Framework 508 lines (+155), the largest part: the checks are most
of it. `model_proposed` 920 (+128): `physics_driver.py` 66 (was 106; the three
methods, the accumulators dict and the driver's own recipe instances are
gone), muphys and tmx each gain a five-line `Update` block. Counts unchanged
from 07. A sixth row of the matrix, the example at dt = 0.3, guards the order
of sum and product. Open with the seniors: this puts the update declaration on
the process; the alternative is v4's `apply` method on the component. Same
declarations either way, different owner of the schedule.

**Checks.** As 07, plus `test_updates_reads_the_processes_update_blocks`,
`test_accumulate_then_update_applies_dt_once_and_runs_the_hooks_once`,
`test_updates_refuses_inconsistent_declarations`, and the `dt03` row in
`test_equivalence.py`.

## 09 Composition and Plan

**on hold**: depends on the providers of 04 and 05 and the updates of 08.

**Problem.** The composer calls three things per child: provide, collect, run.
Providers run eagerly once per pass whether or not the child that needs them
runs: `u` is derived for tmx on steps tmx is inactive. Two composites deriving
one quantity by different recipes go unnoticed. Nothing refuses an aliased
`out` on a component that cannot run in place (the dycore). The relocation of
`theta_v` to half levels is a recipe like any other, with nothing recording
that it moves a quantity between two of its places.

**Adds.** `composition(children, sizes, input=, output=) -> Composition`:
`resolve` and `updates` in one call, plus `needs`, what each child and hook
needs of the providers, transitively, dependencies first. `Composition.begin()
-> Plan`: one pass with fixed inputs, a new plan per substep, step or output.
`Plan.run(child, inputs=(...), outputs=(...), **plain)` is the composer's one
verb: provide the providers the child needs, if not yet run in this plan,
skipping any whose output the child's own states carry (supplied wins, whether
or not the provider ran for another child); collect from the supplied states
and those; refuse an undeclared alias; run. A provider runs at most once per
plan, at the first child that needs it, and not at all when no child that runs
needs it. A child that writes into a supplied state through `outputs=` drops the
providers reading it from the plan's cache. `Plan.accumulate(process, output,
*supplied)` provides for the tendency recipes before running them;
`Plan.update(input, output, dt)` provides for the hooks, applies the sums and
runs the hooks through the same alias check. `Component.in_place`: the Output
leaves that may share the same-quantity Input leaf's buffer (diffusion, the
physics update, the dycore's running mass flux sum); any other alias is
`AliasedOutput`. `DERIVATIONS`, one recipe per quantity at a place across
composites (the second composite's init fails); process-wide, one model per
interpreter, and filled only once a `resolve` succeeds. `RELOCATIONS` and
`@relocation` on `ThetaVToHalfLevels`: one recipe per (quantity, from, to),
the table a family-level lookup could read later.

The drivers now read as a schedule: `plan.run(self.diffusion, inputs=(next,),
outputs=(next,), dtime=info.dtime)`; one `composition` over the five children
in `Icon4pyDriver`, one over the processes in `PhysicsDriver`.

**Costs.** Framework 653 lines (+145). `model_proposed` 1061 (+141):
`physics_driver.py` 57 (was 66), `driver.py` 74 (was 75). Counts: `u` is now
derived only on the two steps tmx runs, 8/6/8 for the example and tmx-only,
4/2/8 without output, the rest unchanged; `temperature` stays at 8 because the
EOS hook reads it on every physics pass. The memo scope is the plan, not the
composition: "is this buffer current" is a runtime question tied to one pass
with fixed inputs, which is why `begin()` exists.

**Checks.** As 08, plus
`test_composition_runs_a_provider_once_per_plan_and_only_when_needed`,
`test_plan_run_refuses_an_undeclared_alias`,
`test_relocation_registers_one_recipe_per_edge`,
`test_derivations_are_checked_across_composites`, the lazy counts in
`test_equivalence.py`; an autouse fixture snapshots and restores the two
registries around each test.

## 10 Dataflow

**on hold**: reads the declarations that 05 to 09 add.

**Problem.** What a component reads, produces and updates is in its
declarations, and nothing prints them together: icon4py's physics processes
carry `inputs_properties`/`outputs_properties` dicts, the dycore, diffusion,
advection and IO carry nothing, and no view lists them side by side with the
wiring the compositions built.

**Adds.** `dataflow(*components) -> str`, one line per component from its
declarations alone: `reads`, `produces`, `<- Recipe` on a derived leaf, and
`updates:` for a process; an instance for a component whose `Input` is built
per instance (IO). `run.py` prints it for `example.yaml` before the table, in
the order the drivers run it, the providers read off the compositions:

```
ThetaVToHalfLevels | reads: ThetaV@CellK | produces: ThetaV@CellKHalf
SolveNonhydro | reads: Vn, W, Rho, Exner, ThetaV@CellK, ThetaV@CellKHalf <- ThetaVToHalfLevels, HorizontalMassFlux | produces: Vn, W, Rho, Exner, ThetaV@CellK, HorizontalMassFlux
...
PhysicsDriver | reads: Vn, Exner, ThetaV@CellK, Qv | produces: Vn, Exner, ThetaV@CellK, Qv
TemperatureFromThetaExner | reads: ThetaV@CellK, Exner | produces: Temperature
UFromVn | reads: Vn | produces: U
IOMonitor | reads: Temperature <- TemperatureFromThetaExner, U <- UFromVn | produces: -
```

**Costs.** Framework 678 lines (+25). Nothing else changes: a report, not a
mechanism, and last in the stack because it reads everything the earlier
parts declare. Counts unchanged from 09.

**Checks.** As 09, plus `test_dataflow_lists_reads_and_produces_by_label`.
