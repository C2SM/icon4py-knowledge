# Components MWE: design, one section per part

Minimal working example of the `State`/`Component` design for icon4py. The
design is built as a stack: each part is one branch and one PR on top of the
previous one, each section below is that PR's body. Every part keeps both
models bit-exact on the config matrix of `run.py`.

`model_current` is icon4py as it was just before part 01 was merged
(C2SM/icon4py@b6f260e4b, the parent of #1510's merge commit). Part 01 is
C2SM/icon4py#1510 as merged, so `model_proposed` on this branch is a trimmed
copy of icon4py's `main` after #1510. From part 02 on, `model_proposed` is the
design ahead of icon4py.

## Goal

- same quantities, same scalars, same arithmetic, same loop, same output; the
  only thing that differs is how components declare, receive and return data;
- both models are faithful trimmed copies of icon4py: real module paths, real
  class, method, attribute, argument and dict-key names;
- both models read the same config; `run.py` asserts equality over a config
  matrix and counts how often each side computes `temperature`, `u` and
  `theta_v` on half levels;
- both models pass `mypy --strict`.

Out of scope: real physics, real grids, halo exchange, restart, IO cadence
beyond "every step", time windows of the physics processes, `w` and `v`
tendencies, virtual temperature and pressure, py2fgen, pint units.

## Scope

### Quantities

| quantity      | dims        | role                                                      |
|---------------|-------------|-----------------------------------------------------------|
| `vn`          | Edge, K     | prognostic, now/next pair, swapped per dynamics substep   |
| `w`           | Cell, K     | prognostic, same pair                                     |
| `rho`         | Cell, K     | prognostic, same pair                                     |
| `exner`       | Cell, K     | prognostic, same pair                                     |
| `theta_v`     | Cell, K     | prognostic, same pair                                     |
| `theta_v_ic`  | Cell, KHalf | `theta_v` on half levels, computed and read by the dycore |
| `qv`, `qc`    | Cell, K     | tracers, optional (`ntracer`), now/next pair, swapped once per time step |
| `vn_traj`     | Edge, K     | `vn` averaged over the substeps by the dycore, read by tracer advection |
| `mass_flx_me` | Edge, K     | summed over the substeps by the dycore, read by tracer advection |
| `ddt_vn_apc`  | Edge, K     | vn advective tendency, predictor/corrector pair swapped by the driver |
| `temperature` | Cell, K     | derived from `theta_v`, `exner`; advanced by the physics, read by IO |
| `u`           | Cell, K     | derived from `vn`; advanced by the physics, read by IO    |
| `pflx`        | Cell, K     | muphys precipitation flux, a physics diagnostic           |
| `sensible_heat_flux` | Cell  | surface sensible heat flux, computed by surface, read by tmx |

Tendencies: `tend_temperature` (muphys, tmx), `tend_qv` (muphys, tmx),
`tend_qc` (muphys), `tend_u` (tmx). Scalars: `dtime`, `substep_dtime`,
`ndyn_substeps`, `at_first_substep`, `at_last_substep`, the simulation time.
Process cadences come from the config (`example.yaml`: muphys and surface every
step, tmx every 2).

### Grid, data, operations

4 cells, 6 edges, 3 levels (4 half levels). Fields are gt4py fields
(`gtx.zeros`), arithmetic in place on `.ndarray`, edge/cell transfers are
slices. Initial data is deterministic and distinct per quantity, so ordering
mistakes change the numbers. `ops.py` has one short function per "stencil",
named after the icon4py program it stands in for (`dycore_step`,
`interpolate_to_half_levels`, `compute_advection_in_horizontal_momentum`,
`diffuse`, `advect`, `compute_temperature`,
`edge_2_cell_vector_rbf_interpolation`, `muphys`, `surface`, `tmx`,
`update_exner_and_theta_v`, `compute_vn_from_uv`), shared by both models, with a
call counter.

### Time loop (identical in both models)

Output of the initial state, then per time step: `ndyn_substeps` dycore
substeps (the driver swaps the `ddt_vn_apc` pair on all but the first; the
dycore computes the predictor tendency on the first, `theta_v` on half levels,
`dycore_step(now, next)`; the driver swaps the prognostic pair unless last),
diffusion in place on `next`, tracer advection `now` to `next`, physics on
`next`, swap both pairs, output the configured variables.

The physics is ICON AES's sequential coupling: diagnose `temperature` and `u`
from the prognostics, then for each process in config order run it (or reuse
its last tendencies on a step it skips), add its tendencies to the sums, and
add them to `temperature`, `u` and the tracers in place, so the next process
reads the advanced values. At the end `exner` and `theta_v` follow from the
final temperature (`update_exner_and_theta_v`), and `vn += dt
compute_vn_from_uv(sum(tend_u))`. tmx reads the surface flux that surface
computed in the same step.

The output assembles, by name, the requested prognostics, active tracers,
diagnostics (`temperature` and `u`, recomputed from the prognostics only when
asked for) and physics diagnostics.

4 steps, 2 substeps, six configs: `example.yaml`; tmx and surface only; no
physics; no output; prognostics, a tracer and a physics diagnostic out with
muphys only; dry (no tracers, no physics).

## `model_current`

A trimmed copy of icon4py at C2SM/icon4py@b6f260e4b: driver, states, dycore,
diffusion, tracer advection, the configurable output of #1523
(`OutputStateAssembler`, `DiagnosticsComputer`, `driver_output_sources`) and
the sequential physics driver of #1526 (`PhysicsState`, `Tendencies`,
`PhysicsProcess`, `ProcessTimeControl`, the muphys, surface and tmx components
with their `inputs_properties`/`outputs_properties` metadata dicts and the
per-process `as_component_input` adapters, a process reading another's output
by name through `PhysicsState.diagnostic_output`). 951 non-blank lines in 33
modules.

## 01 Typed states and components

C2SM/icon4py#1510 as merged, trimmed. Its design document is icon4py's ADR
0004 (`docs/development/ADRs/0004_typed_states_and_components.md`).

**Problem.** A physics component in icon4py receives `dict[str, DataField]`
and returns one. Which keys it needs and produces is in a side table of
`FieldMetaData`, and nothing checks that its `as_component_input` adapter
agrees with it. The dycore, diffusion and advection take rigid dataclasses of
`gtx.Field`, and a field is its dimensions and dtype to mypy: passing
`theta_v` where `exner` is expected is not a type error.

**Adds.** Four modules in `model_proposed/common/` (253 lines):

- `quantity.py`: `Quantity`, a type-level tag, one subclass per quantity at
  one place on the grid, never instantiated: `units`, CF `standard_name` where
  the CF table has one, `long_name`, `dims` and `precision` (`"wp"` or `"vp"`),
  all on the class. Tags are named `<Quantity>On<Place>` (`ThetaVOnCellK`,
  `ThetaVOnCellKHalf`) in `quantities.py`. Tendencies are tags of their own
  under the `Tendency` marker base (icon4py's `FieldKind.TENDENCY`), units
  written by hand.
- `field.py`: `Field[Q]`, a gt4py field tagged by its quantity. It subclasses
  gt4py's `NdArrayField`, so stencils take it as is; `Field(quantity, data)`
  shares `data`'s buffer, and a field gt4py derives from it (arithmetic,
  slicing) is a plain gt4py field. The tag is a phantom, invariant type
  parameter: `Field[VnOnEdgeK]` and `Field[ThetaVOnCellK]` are different types
  to mypy. `zeros(quantity, sizes)`, and `require(field, name)` for an optional
  leaf a caller needs.
- `state.py`: `State`, a frozen, keyword-only, identity-equal dataclass of
  typed leaves. A leaf is `Field[Q]`, `Field[Q] | None` (optional), a
  `Pair[Field[Q]]`, or a plain value. Free functions read the declarations
  back: `fields(state, kind, exclude)` the present leaves by name,
  `allocate(cls, sizes, fill=, only=, **plain)`, `copy(src, dst, kind)`,
  `leaf_quantities(cls)`. `Empty`.
- `component.py`: `Component[I, O]`, a `Protocol` of `Input`, `Output` and
  `run(input, output) -> output`. The caller owns every buffer and says where
  `run` writes, numpy `out=` style. Whether `output` may alias `input` is the
  component's business; `copy_to_output(input, output)` starts an in-place
  component from a copy when the caller passes distinct buffers.

`states.py` holds the states the driver owns: `PrognosticState`,
`TracerState` (optional leaves, `TracerConfig` says which are present),
`PrepAdvection`, `DycoreDiagnostics` (the `ddt_vn_apc` pair and `theta_v_ic`)
and `Diagnostics`.

Every component is a `Component` with typed views. The dycore's `Output`
names the two members of the pair as two leaves; the driver still swaps the
pair. The physics processes `Muphys`, `Surface` and `Tmx` are plain
components; each module has a `collect_input(PhysicsState) -> Input`, the
typed `as_component_input`. `PhysicsProcess[I, O]` wraps one with its
`collect_input` and its `ProcessTimeControl`, generic so that mypy checks the
pair. `PhysicsState` is a `State` of views the physics driver builds per step
in `_diagnose`: onto its `Input` (the prognostics), onto its `Output` (the
tracers and the diagnostics it advances) and onto the surface output tmx reads
(`COMPUTED_BY_PROCESSES`). `PhysicsDriver` is a `Component` whose four private
methods `_diagnose`, `_accumulate_tendencies`, `_update_state` and
`_update_prognostics` are `model_current`'s `PhysicsState` and `Tendencies`
methods, keyed by quantity instead of by output name. The output is not a
component: `OutputStateAssembler` names every variable by its quantity's
standard name and reads the leaves of the states by it.

Each place a later part replaces carries a `NOTE: temporary, replaced in part
NN` comment, as on icon4py's `main`.

**Where this part departs from icon4py.** `zeros` and `allocate` take sizes
instead of a grid and an allocator. No `CuPyField`. Process cadences come from
the config; on icon4py's `main` every process runs every step.

**Costs.** Every `Input` and `Output` view is spelled out by keyword at the
call site (`driver.py` 147 lines in `model_current`, 228 in `model_proposed`),
and so is every process's `collect_input`. The physics state is built by hand
per step. `Field` builds on gt4py internals (`NdArrayField`, `from_array` as
the construction funnel). A quantity and its place are one tag, so
`ThetaVOnCellK` and `ThetaVOnCellKHalf` are unrelated types. `vn_traj` shares
`VnOnEdgeK` with `vn`. Nothing links a tendency to its quantity.
`model_proposed` is 1174 non-blank lines in 23 modules against 951 in 33 for
`model_current`. Call counts are those of `model_current` in every row.

**Checks.** `run.py` (six configs, bit-exact); `test_equivalence.py` (the same
matrix as pytest, with the call counts); `test_framework.py` (8 unit tests and
`static_checks`, a block of quantity mismatches under `# type: ignore` that
mypy must flag: strict mode reports an unused ignore); `mypy --strict`;
`ruff check`.

## 02 Collect

**Problem.** Every view is spelled out by keyword at the call site: ten lines
for the dycore's `Output` in the driver, the same leaves again for diffusion,
advection and the physics, a `collect_input` function per physics process
plus the generic `PhysicsProcess` to pair it with the right component, and a
physics state whose surface-flux leaf and `COMPUTED_BY_PROCESSES` table exist
only so that tmx can read what surface computed. A leaf renamed in a `State`
means editing every call site, and the same wiring is written once per
consumer.

**Adds.** `state.collect(cls, *states, **plain)`: one leaf per `Field`
declaration of `cls`, picked from the given states by quantity; plain leaves
by keyword, and a field given by keyword wins over the pool. Pointer selection
only, never computes. A `None` leaf of a state is not a source. A required
leaf without a source is `MissingInput`, an optional one is `None`.
`AmbiguousSource` fires when a leaf asks for a quantity with two different
buffers in the pool (the same buffer twice is fine, so a state passed as both
input and output of an in-place component collects). Composers now pass
states, not leaves:

```python
self.granules.diffusion.run(
    state.collect(diffusion.Diffusion.Input, prognostic_states.next, dtime=dtime),
    state.collect(diffusion.Diffusion.Output, prognostic_states.next),
)
```

The driver's five hand-written view builders are gone. Each physics process
collects its component's `Input` from the physics state and the other
processes' outputs (`PhysicsProcess.sources`, set by the physics driver once it
has allocated them), so the `collect_input` functions go, the surface flux leaf
leaves `PhysicsState`, and `COMPUTED_BY_PROCESSES` goes: tmx finds the surface
flux in the surface output by its quantity. `_diagnose` builds the physics
state with `collect` from the driver's `output`, which continues `input`, and
the `rho` only `input` has.

`vn_traj` gets its own quantity, `TimeMeanVnOnEdgeK`: it lives next to `vn` in
the dycore's `Output`, so with a shared `VnOnEdgeK` neither leaf could be
collected. This reverses ADR 0004's rule that a time-averaged variant of a
quantity at the same place reuses the tag.

The physics state stays. With sequential coupling a process reads the
advanced temperature, u and tracers of the driver's `output` and the `rho` of
its `input`, and `input` and `output` have distinct buffers whenever the caller
passes them (the tests): a pool of both would be ambiguous. `PhysicsState` is
that pool, built once per step, as ICON's dyn2phy. icon4py's NOTE "a generic
`TimeGatedComponent`, once the physics state goes" does not apply; whether
`PhysicsProcess` becomes generic is left for when something outside the
physics is time gated.

**Costs.** Framework 282 lines (+29). `model_proposed` 1079 (-95):
`driver.py` 159 (was 228), the physics driver package 210 (was 232). Wiring
errors at a composer call site move from mypy to runtime (`MissingInput`, the
dataclass's `TypeError` for a plain leaf), and mypy no longer pairs a process
with its input. Two leaves of one quantity in one state cannot be collected:
the dycore's `Output` names both members of the advective tendency pair, so
the driver passes them by keyword. Scalars stay plain leaves, passed by
keyword. `field.require` goes, unused. Counts unchanged.

In icon4py, tmx's internal `TmxSurfaceFluxState` copies six of the eight
leaves of the surface output into the bundle its inner computation takes.
`Tmx.Input` already declares the six fluxes by quantity, so the bundle goes
when the inner computation reads them off the input; that is the "two
conventions" question (dataclass bundles or keyword fields), not this part's.

**Checks.** As 01, plus `test_collect_picks_leaves_by_quantity` (pick from two
states, the same buffer twice, keyword wins, an optional leaf without a source,
a `None` leaf not being a source, `MissingInput`, `AmbiguousSource`).

## 03 Dims

Our proposal; the decisions marked open are for msimberg, who owns this part.

**Problem.** A quantity tag also fixes the place on the grid and the
precision. `ThetaVOnCellK` and `ThetaVOnCellKHalf` are two unrelated
quantities: the CF name and units are written twice or left off one, and a
tendency or a time mean would exist per place. The place and the precision are
checked nowhere: to mypy gt4py's `CellKField` and `CellKHalfField` are one type,
and `wpfloat` and `vpfloat` are both `float64` (`type_alias.py`), so
`fa.EdgeKField[vpfloat]` accepts a `CellKField[wpfloat]` (checked with
`mypy --strict` against icon4py's own aliases). Precision is not even a
property of the quantity: on icon4py's `main` `VnOnEdgeK` is `wp` and
`VnOnEdgeKHalf` is `vp`.

**Adds.** Two more kinds of type-level tag next to `Quantity`: `Place`
(`place.py`), with the gt4py dimensions of a field there (`Cell`, `CellK`,
`CellKHalf`, `Edge`, `EdgeK`, `EdgeKHalf`), and `Precision` (`field.WP`,
`field.VP`). `Field[Q, D, P]` takes all three. A quantity is one tag with its
metadata, and declares the places it lives at, with the precision at each, as
nested aliases:

```python
class Vn(quantity.Quantity, standard_name="normal_velocity", units="m s-1"):
    type EdgeK = field.Field[Vn, place.EdgeK, field.WP]
    type EdgeKHalf = field.Field[Vn, place.EdgeKHalf, field.VP]
```

A leaf is `vn: qty.Vn.EdgeK`. `Quantity` loses `dims` and `precision`;
`Quantity.places()` reads the aliases back. A place or a precision the quantity
does not declare is refused where the `State` class is defined
(`InvalidDims`; to mypy `field.Field[Vn, place.CellK, field.WP]` is a valid
type). A place or precision mismatch between two declared fields is a type
error (`static_checks`), which gt4py cannot give. `zeros(quantity, place,
precision, sizes)`. `collect` keys its pool by `(quantity, dims)`, the dims
read off the field's domain, and names a leaf by its quantity, with the place
appended where the quantity lives at more than one (`ThetaV@CellK`).

At run time the place and the precision are the field's domain and dtype;
`Field(quantity, data)` keeps its two arguments, so icon4py's construction
sites change only in the quantity they name.

Alternatives, all open:

- Plain annotations, `theta_v: field.Field[qty.ThetaV, place.CellK, field.WP]`
  with no aliases: no declaration of where a quantity lives, so nothing to
  refuse an invalid place, and every leaf spells three tags. We prefer the
  aliases: the alias line is the declaration, and a leaf stays short.
- The gt4py dtype as the parameter, `Field[Q, D, T]`, as icon4py's NOTE in
  `quantity.py` has it: no static gain, since `wpfloat` and `vpfloat` are one
  type to mypy. The phantom `WP`/`VP` keeps the two apart and maps to the
  dtype at allocation.
- Precision kept on the quantity: wrong for `Vn` above.
- gt4py's `Dims[...]` as `D`, so that `Field[Q, D, P]` is also a
  `gtx.Field[Dims[...], T]` to mypy: it adds no check (the probe above), and
  `Field` already passes wherever a gt4py field is expected, since it subclasses
  `NdArrayField`. Not pursued.

Open beyond these: `Field(quantity, data)` trusts the annotation, nothing
checks the domain and dtype of `data` against `D` and `P` at run time; a check
in `zeros`/`allocate` is free, one in `Field.__init__` costs every
construction. Whether `Place` should be named `Dims`, as the pitch and this
part's title have it. If a quantity may live at one place in two precisions, the
keys of `collect` and of 05's derivations must include the precision, and
`Field` must carry `P` at run time: in double precision `wpfloat` and `vpfloat`
are one dtype, so the field's dtype cannot tell them apart.

**Costs.** Framework 334 lines (+52). `model_proposed` 1141 (+62).
`quantities.py` 42 (was 34): a tag is a class line plus an alias line per
place. `Field` takes three arguments, hidden behind the alias at every leaf.
`places()` reads the class body; nothing else is automated. In icon4py the 105
tags of `quantities.py` collapse to one per quantity. Counts unchanged.

**Checks.** As 02, with three tests renamed for the place
(`test_quantity_is_a_tag_with_metadata_and_places`,
`test_allocate_follows_the_declared_place`,
`test_collect_picks_leaves_by_quantity_and_place`, the last now picking by
place too), plus `test_a_place_the_quantity_does_not_declare_is_refused` (a
place and a precision) and three lines in `static_checks` (another quantity,
another place, another precision).

## 04 Recipes

**Problem.** A derived quantity is computed wherever someone needs it:
`temperature` and `u` in `PhysicsDriver._diagnose` for the physics and again in
`DiagnosticsComputer` for the output, exner and theta_v from the temperature and
vn from the summed u tendency in `_update_prognostics`. Each site names the
stencil; what is derived from what is in the argument order of an `ops` call.
A new consumer of `u` has to know the stencil's name.

**Adds.** `common/recipes.py` (55 lines): `TemperatureFromThetaExner`,
`UFromVn`, `VnTendencyFromUTendency`, and `ExnerThetaFromTemperature`, which
updates rather than derives (its outputs are among its inputs, `output` may
alias `input`). Each is a plain `Component`: `Input`, `Output`, `run`. There is
no `Recipe` base, nothing reads one yet. The caller owns the outputs, as for
every component since #1510: the physics driver runs the two diagnostics
recipes into its `output` (the physics state) and the phy2dyn pair at the end of
the step, the output runs the two diagnostics recipes into the driver's
`Diagnostics`, which the physics and the output share as on icon4py's `main`.
The drivers still decide when.

`theta_v` on half levels stays inside the dycore: icon4py computes it with the
dycore's own stencils, so there is no `ThetaVToHalfLevels` recipe and no
relocation (09) built on it.

In icon4py `ExnerThetaFromTemperature` also reads rho and the virtual
temperature, and has an optional perturbed exner leaf on both sides that picks
one of its two programs.

**Costs.** `model_proposed` 1214 (+73): `recipes.py` 55, the physics driver
133 (was 123), `driver_diagnostics.py` 32 (was 26). A recipe call is longer
than the `ops` call it replaces. The u tendency sum is a bare field, so its view
is built by keyword. Nothing checks that two consumers derive a quantity the
same way; 05 and 09. Counts unchanged.

**Checks.** As 03, plus `test_a_recipe_derives_into_the_callers_buffers`.

## 05 Derived inputs

**Problem.** The composer knows which recipes its children need and runs them
by hand: the physics driver derives temperature and u at entry whether or not a
configured process reads them, and a process that starts reading a new
diagnostic needs a matching line in its composer. Who needs what is written in
two places, and nothing says which recipe a process expects its temperature to
come from.

**Adds.** `state.derived_by(recipe)`, `Annotated` metadata on an `Input` leaf:
the composer derives the leaf with `recipe` unless it supplies it.

```python
class Input(state.State):
    te: Annotated[qty.Temperature.CellK, state.derived_by(recipes.TemperatureFromThetaExner)]
```

The leaf's type is unchanged to mypy and the leaf stays required: a view built
by hand without it is a `TypeError` and a mypy error, not a marker stored as a
value (a leaf default, the alternative, needs `derived_by` typed `Any` and a
runtime guard). `state.sources(cls)` reads the derived leaves back.
`derivation.resolve(children, sizes, coupling=)` collects the recipes the
children name, transitively, one per quantity at a place (the precision follows
the place, part 03), and orders them dependency first. Two recipes for one
quantity at a place, a recipe named on a leaf it does not produce, and a cycle
are `InconsistentDerivation`. The `Resolution` allocates one output per provider
once: the caller owns the buffers, and the resolution is the caller.
`Resolution.provide(*supplied)` runs every provider once, each collecting from
the supplied states and the outputs before it.

The physics processes declare what they derive: muphys's `te`, surface's and
tmx's `temperature` and tmx's `u`, and phy2dyn's `ExnerThetaFromTemperature`
its `temperature`. The physics driver resolves its processes and the phy2dyn
recipe once, with `coupling="the physics couples its processes sequentially"`,
and at entry builds the physics state from its `output`, `rho` and what the
resolution provides. `_diagnose` is gone, and so are `temperature` and `u` from
the physics driver's `Output`: they live in the resolution's buffers, which the
processes advance in place. Under sequential coupling the derived temperature a
process reads is the one at entry advanced by the processes before it, so all
processes must agree on its recipe: a process naming another recipe for
temperature is refused, not silently given the temperature another recipe
started. A process reading a quantity without `derived_by` takes whichever
recipe the others named. Parallel coupling could allow one recipe per process,
each from step-start values; that is the update schedule, part 08.

The output is not a component yet, so it keeps running its recipes by hand
(06). Whether two composites derive a quantity the same way is checked in 09.

**Costs.** Framework 440 lines (+106): `derivation.py` 79, `state.py` +27.
`model_proposed` 1316 (+102). A derived leaf is one `Annotated` longer. The
providers run once per physics step whatever the processes' cadence: `u` is
derived for tmx on steps tmx skips. Counts follow the config on the physics
side: `u` is derived only when tmx is configured, so the prognostics row (muphys
only) computes it 0 times instead of 4; `temperature` every physics step,
phy2dyn reads it.

**Checks.** As 04, plus `test_derived_by_is_annotated_metadata_on_the_declaration`,
`test_resolve_allocates_the_providers_and_provide_runs_them`,
`test_resolve_refuses_an_inconsistent_derivation` (with the coupling in the
message), `test_resolve_refuses_a_cycle`, and the per-config counts in
`test_equivalence.py`.
