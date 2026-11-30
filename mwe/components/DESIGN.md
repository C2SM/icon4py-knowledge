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
