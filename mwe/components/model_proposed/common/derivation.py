"""Derived inputs: the recipes a composite's children name, resolved into providers."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence
from typing import Any

import gt4py.next as gtx

from model_proposed.common import component, place, quantity, state

type Key = tuple[type[quantity.Quantity], type[place.Place]]


class InconsistentDerivation(TypeError):
    pass


@dataclasses.dataclass(frozen=True)
class Resolution:
    """
    The providers of one composite, dependency first, each with the output it owns.

    `provide(*supplied)` runs each provider once, collecting its input from `supplied` and the
    outputs of the providers before it, and returns the providers' outputs.
    """

    providers: tuple[component.Component[Any, Any], ...]
    outputs: tuple[state.State, ...]

    def provide(self, *supplied: state.State) -> tuple[state.State, ...]:
        for i, (provider, output) in enumerate(zip(self.providers, self.outputs, strict=True)):
            provider.run(state.collect(provider.Input, *supplied, *self.outputs[:i]), output)
        return self.outputs


def resolve(
    children: Sequence[component.Component[Any, Any]],
    sizes: Mapping[gtx.Dimension, int],
    *,
    coupling: str | None = None,
) -> Resolution:
    """
    One provider per quantity at a place that a child's `Input` declares `derived_by`.

    Two recipes for one quantity at a place, a recipe that does not produce the quantity it is
    named for, and a cycle are `InconsistentDerivation`; `coupling` says why one recipe is
    required, in the message.
    """
    named: dict[Key, tuple[type[Any], str]] = {}
    pending = [(type(child).__name__, child.Input) for child in children]
    while pending:
        reader, input_cls = pending.pop(0)
        for name, (quantity_, place_, source) in state.sources(input_cls).items():
            key, where = (quantity_, place_), f"{reader}.{name}"
            if key in named:
                recipe, first = named[key]
                if recipe is not source.recipe:
                    because = f" {coupling}, so" if coupling else ""
                    raise InconsistentDerivation(
                        f"{state.label(*key)}:{because} one recipe is required, got {recipe.__name__} "
                        f"({first}) and {source.recipe.__name__} ({where})."
                    )
                continue
            if (quantity_, place_) not in _produced(source.recipe):
                raise InconsistentDerivation(
                    f"{where}: {source.recipe.__name__} does not produce {state.label(*key)}."
                )
            named[key] = (source.recipe, where)
            pending.append((source.recipe.__name__, source.recipe.Input))
    order = _ordered({recipe for recipe, _ in named.values()})
    providers = tuple(recipe() for recipe in order)
    return Resolution(providers, tuple(state.allocate(p.Output, sizes) for p in providers))


def _produced(recipe: type[Any]) -> set[Key]:
    return state.keys(recipe.Output)


def _read(recipe: type[Any]) -> set[Key]:
    return state.keys(recipe.Input)


def _ordered(recipes: set[type[Any]]) -> list[type[Any]]:
    """The recipes, each after the ones producing what it reads."""
    done: list[type[Any]] = []
    while len(done) < len(recipes):
        ready = sorted(
            (
                r
                for r in recipes - set(done)
                if all(not (_read(r) & _produced(other)) for other in recipes - set(done) if other is not r)
            ),
            key=lambda r: r.__name__,
        )
        if not ready:
            raise InconsistentDerivation(f"A cycle among {sorted(r.__name__ for r in recipes - set(done))}.")
        done.extend(ready)
    return done
