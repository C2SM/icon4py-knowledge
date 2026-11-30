# Phantom Types in Python: Making the Type Checker Validate Meaning

A type checker normally answers questions about *representation*. Is this a `float`? Is this a `dict[int, float]`? It knows nothing about what the data *means*. Two arrays of floats, one holding temperatures in kelvin and the other normal velocities in m s⁻¹, look identical to it, and swapping them is a bug it cannot see.

**Phantom types** close that gap. You attach extra, purely static information to a type and let the checker enforce rules about it. This document uses a small example to explain the idea and then shows how it generalizes.

> The `Field` class used throughout is a deliberately minimal placeholder, a `dict[int, float]`, so that attention stays on the typing technique rather than on the data structure. The same technique applies unchanged to real array or field containers.

---

## 1. The problem: metadata the checker cannot see

A common first attempt attaches meaning with `typing.Annotated`:

```python
from typing import Annotated

class Quantity:
    def __init__(self, name: str, units: str, cf_key: str | None = None) -> None: ...

type Field = dict[int, float]
type VnField = Annotated[Field, Quantity("normal_velocity", units="m s-1", cf_key="vn")]
type TaField = Annotated[Field, Quantity("air_temperature", units="K", cf_key="ta")]

def advect(vn: VnField) -> None: ...

ta: TaField = {0: 288.15}
advect(ta)  # accepted by the type checker
```

The call is accepted because, by specification, `Annotated[T, x]` is just `T` to a static checker. The metadata `x` is ignored and is only available to runtime code that explicitly looks for it. Both aliases reduce to `dict[int, float]`, so they are interchangeable.

The fix is to move the metadata out of an opaque runtime *value* and into a *type*, where the checker can reason about it.

---

## 2. What is a phantom type?

A **phantom type parameter** is a type parameter that does not appear in the data the type actually holds. It is not the type of any element, attribute, or return value. It exists only so that different instantiations of the same container are *different types* to the checker.

```python
class Field(dict[int, float], Generic[Q]): ...
#                  ^^^^^^^^^^         ^
#   what is stored (always floats)    what it means (phantom)
```

`Field[NormalVelocity]` and `Field[Temperature]` store the same thing, `int → float`, but the checker treats them as unrelated types. The parameter `Q` is a "phantom": it haunts the type without materializing in the data.

The idea is old and language-independent:

- **Haskell/OCaml.** `newtype Distance unit = Distance Double` is the textbook example.
- **Rust.** `std::marker::PhantomData<T>` exists precisely to declare an unused type parameter.
- **C++.** Tag types in templates, for example `std::chrono::duration<Rep, Period>`, where `Period` never appears as stored data yet makes seconds and milliseconds distinct types. Unit libraries such as mp-units take this much further.

---

## 3. The example: quantities as phantom types

### 3.1 Quantities become tag classes

Each physical quantity becomes a class. It is never instantiated; it exists to be *named in types*. Its CF metadata lives on the class as `ClassVar`s, so it is still available at runtime.

```python
from collections.abc import Iterable, Mapping
from typing import ClassVar, Generic, TypeVar, final, get_args


class Quantity:
    """Base for type-level quantity tags. Subclasses are never instantiated."""

    name: ClassVar[str]
    units: ClassVar[str]
    cf_key: ClassVar[str | None]

    def __init_subclass__(
        cls, *, name: str, units: str, cf_key: str | None = None, **kwargs: object
    ) -> None:
        super().__init_subclass__(**kwargs)
        cls.name, cls.units, cls.cf_key = name, units, cf_key

    def __new__(cls, *args: object, **kwargs: object) -> "Quantity":
        raise TypeError(f"{cls.__name__} is a type-level tag, not a value")

    @classmethod
    def parent(cls) -> type["Quantity"] | None:
        base = cls.__mro__[1]
        return base if base is not Quantity else None
```

The catalogue of quantities follows. The former `parent` attribute is now expressed through **inheritance**, a relation the type checker understands natively.

```python
class Velocity(Quantity, name="velocity", units="m s-1"): ...

@final
class NormalVelocity(Velocity, name="normal_velocity", units="m s-1", cf_key="vn"): ...

@final
class Temperature(Quantity, name="air_temperature", units="K", cf_key="ta"): ...
```

`@final` on the leaf quantities stops anyone from subclassing them and silently creating a new subtype.

### 3.2 The container becomes generic over the quantity

```python
Q_co = TypeVar("Q_co", bound=Quantity, covariant=True)


class Field(dict[int, float], Generic[Q_co]):
    __slots__ = ("_quantity",)
    _quantity: type[Quantity]

    def __init__(
        self,
        quantity: type[Q_co],
        data: Mapping[int, float] | Iterable[tuple[int, float]] = (),
        /,
    ) -> None:
        super().__init__(data)
        self._quantity = quantity

    @property
    def quantity(self) -> type[Q_co]:
        return self._quantity  # type: ignore[return-value]


type VnField = Field[NormalVelocity]
type TaField = Field[Temperature]
```

Two details matter here:

- `bound=Quantity` restricts the parameter, so `Field[str]` is itself a type error. Only real quantities can tag a field.
- Passing the tag class to the constructor lets the checker **infer** the parameter. `Field(NormalVelocity, ...)` is inferred as `Field[NormalVelocity]` with no explicit annotation.

### 3.3 What the checker now validates

```python
def advect(vn: VnField) -> None: ...
def any_velocity(v: Field[Velocity]) -> None: ...

vn = Field(NormalVelocity, {0: 1.0})   # inferred: Field[NormalVelocity]
ta = Field(Temperature, {0: 288.15})   # inferred: Field[Temperature]

advect(vn)          # ok
advect(ta)          # error: "Field[Temperature]" is not assignable to "Field[NormalVelocity]"
any_velocity(vn)    # ok: NormalVelocity is a Velocity (see section 4)
any_velocity(ta)    # error: Temperature is not a Velocity
Field(str)          # error: "str" does not satisfy the bound "Quantity"
```

The bug from section 1 is now caught before the code ever runs. At runtime, however, `vn` and `ta` are still ordinary dictionaries: the extra safety costs nothing in data layout.

### 3.4 Generic code that preserves meaning

Phantom parameters flow through generic functions, so you can write operations that are valid for *any* quantity while guaranteeing they do not change it:

```python
def scale[Q: Quantity](f: Field[Q], k: float) -> Field[Q]:
    return Field(f.quantity, {i: k * x for i, x in f.items()})

advect(scale(vn, 2.0))   # ok: still a Field[NormalVelocity]
advect(scale(ta, 2.0))   # error: still a Field[Temperature]
```

The signature `Field[Q] -> Field[Q]` is a machine-checked statement: "scaling does not change what the field represents."

Functions whose *meaning is a conversion* say so in their types just as clearly:

```python
def diagnose_temperature(vn: VnField) -> TaField: ...
```

### 3.5 The metadata is still available at runtime

The checker uses the types. Runtime code can recover the same information from the tag classes, either from an instance or from the annotation itself:

```python
vn.quantity.cf_key                     # "vn"
NormalVelocity.parent()                # Velocity
get_args(VnField.__value__)[0].units   # "m s-1"
```

A single definition therefore serves both worlds: static checking, and runtime uses such as I/O, CF attribute writing, or logging.

---

## 4. Variance: how the hierarchy reaches the checker

Should a `Field[NormalVelocity]` be accepted where a `Field[Velocity]` is expected? This is a question of **variance**:

- **Invariant** (the default for mutable containers). `Field[NormalVelocity]` and `Field[Velocity]` are unrelated.
- **Covariant.** `Field[NormalVelocity]` is a subtype of `Field[Velocity]`, because `NormalVelocity` is a subtype of `Velocity`.

Mutable containers are usually invariant for a good reason. If `list[int]` were a subtype of `list[object]`, you could append a string to a list of ints through the wider reference. With a phantom parameter that danger does not exist: the parameter describes no stored value, and the values are `float` regardless of the tag. Covariance is therefore sound here, and it is what turns the quantity hierarchy into something the checker enforces.

The example declares variance explicitly (`TypeVar(..., covariant=True)`) instead of using PEP 695's `class Field[Q: Quantity]` syntax. With the newer syntax, variance is *inferred* from how the parameter is used. Because a phantom parameter is essentially unused, inference is fragile and has differed between checkers. Being explicit removes that ambiguity.

If the hierarchy should be purely descriptive, so that a normal velocity must **not** be passed where a generic velocity is expected, drop `covariant=True` and the relation disappears from the checker's point of view.

---

## 5. Beyond physical quantities

Nothing in the technique is specific to quantities. Any property that is (a) known when the code is written and (b) not captured by the data's representation can be encoded as a phantom parameter. A few patterns follow.

### 5.1 Several independent properties at once

Parameters combine. The following sketch tags a field with *where* it lives on the grid as well as *what* it represents. This one is **purely phantom**: nothing about location or quantity is stored at runtime.

```python
class Location: ...
class Cell(Location): ...
class Edge(Location): ...

L = TypeVar("L", bound=Location)
Q = TypeVar("Q", bound=Quantity)

class GridField(dict[int, float], Generic[L, Q]): ...

def edge_to_cell[Q: Quantity](f: GridField[Edge, Q]) -> GridField[Cell, Q]: ...

vn_e = GridField[Edge, NormalVelocity]({0: 1.0})
edge_to_cell(vn_e)              # ok -> GridField[Cell, NormalVelocity]
edge_to_cell(edge_to_cell(vn_e))  # error: argument lives on cells, not edges
```

The signature of `edge_to_cell` states a precise contract: it changes the location and preserves the quantity. Field frameworks such as GT4Py use this same idea to type fields by their dimensions.

### 5.2 Typestate: encoding *where you are in a process*

The phantom parameter can also track a state that changes as operations are applied. In a CPU/GPU setting, for example, you can enforce that kernels only ever receive device-resident data:

```python
class MemSpace: ...
class Host(MemSpace): ...
class Device(MemSpace): ...

M = TypeVar("M", bound=MemSpace)

class Buffer(Generic[M]): ...

def to_device(b: Buffer[Host]) -> Buffer[Device]: ...
def to_host(b: Buffer[Device]) -> Buffer[Host]: ...
def launch_kernel(b: Buffer[Device]) -> None: ...

b = Buffer[Host]()
launch_kernel(b)              # error: forgot the transfer
launch_kernel(to_device(b))   # ok
```

The same pattern expresses "validated vs. unvalidated input", "initialized vs. uninitialized grid", "halo exchanged vs. stale", and similar protocol states. Functions that require a state ask for it in their signature. Functions that establish a state return it. The checker then verifies that every path through the program respects the protocol.

### 5.3 The general recipe

1. Identify a property the representation does not capture: units, meaning, location, state, provenance, trust level, and so on.
2. Model each possible value of the property as a tag class. Use inheritance only where substitutability is intended.
3. Make the container generic over a bounded type variable for that property.
4. Write function signatures that *require*, *preserve* (`X[T] -> X[T]`), or *transform* (`X[A] -> X[B]`) the property.
5. Choose the variance deliberately.

---

## 6. Alternatives, and why phantoms are different

| Technique | Checker distinguishes meanings? | Relations between meanings? | Generic code over all meanings? |
|---|---|---|---|
| `Annotated[T, meta]` | No, metadata is ignored | No | Not applicable |
| `NewType("VnField", Field)` | Yes | No, each `NewType` is isolated | No; `scale` needs one version per type or a cast |
| Phantom generic `Field[Q]` | Yes | Yes, via inheritance and variance | Yes, `def f[Q](x: Field[Q]) -> Field[Q]` |

`NewType` is a good fit when you need a handful of unrelated, distinct types. Phantom parameters pay off once the meanings form a family: they share operations and have relations between them.

`Annotated` is still useful alongside phantoms, for runtime-only metadata that should not affect typing, such as documentation or validation hints for a serializer.

---

## 7. Limitations in Python

- **No type-level computation.** Python's type system cannot derive new types by arithmetic. A signature such as "`Field[Length]` divided by `Field[Time]` gives `Field[Velocity]`" must be spelled out as explicit overloads or dedicated functions. Libraries in C++ or Rust can compute derived units automatically; Python cannot.
- **Static only, and erasable.** The guarantees hold only where code is type-checked. `cast`, `Any`, `# type: ignore`, and untyped third-party code all bypass them. Purely phantom parameters are also erased at runtime: `GridField[Edge, NormalVelocity]()` and `GridField[Cell, Temperature]()` produce objects that are indistinguishable at runtime. Store the tag on the instance, as `Field.quantity` does, when runtime code needs it.
- **Inherited operations lose the tag.** Methods inherited from the base representation, such as `dict.copy()` or `|`, return the plain base type. The checker then flags them where the phantom-typed version is expected. In a real container you would override or wrap the operations you rely on.
- **Checker differences.** Explicit specialization at construction (`GridField[Edge, NormalVelocity]()`) and variance inference for unused parameters have historically varied between mypy and pyright. Keep declarations explicit and test with the checker your project uses.

---

## 8. Summary

A phantom type parameter lets the type system carry information that the data itself does not: what a value means, where it lives, or what state it is in. By turning metadata into tag classes and making containers generic over them, you get three things:

- Mixing incompatible values becomes a type error instead of a silent runtime bug.
- Function signatures become checked documentation of what each operation requires, preserves, or changes.
- Relations between meanings, expressed as inheritance plus variance, are enforced automatically.

The runtime representation stays the same throughout: the checker does the extra work, and the data stays plain.
