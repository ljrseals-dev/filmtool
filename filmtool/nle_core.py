"""Frame-exact single-track edit math. Standard library only; inputs are never mutated."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any


class EditError(ValueError):
    pass


@dataclass(frozen=True)
class Item:
    dur: int
    start: int = 0                        # source in-point (clips)
    ref: Any = None                       # None means gap
    avail: tuple[int, int] | None = None  # media bounds [first, end), if known

    @property
    def gap(self) -> bool:
        return self.ref is None


def _int(*values) -> None:
    if any(type(v) is not int for v in values):
        raise EditError("frame values must be integers")


def _at(items, i) -> Item:
    _int(i)
    if not 0 <= i < len(items):
        raise EditError("no item at that position (a neighbour is required)")
    return items[i]


def _clip(items, i) -> Item:
    item = _at(items, i)
    if item.gap:
        raise EditError("operation needs a clip, not a gap")
    return item


def _reshape(item: Item, head: int = 0, tail: int = 0) -> Item:
    """Move the in-point by head and the out-point by tail."""
    dur = item.dur - head + tail
    if item.gap:
        if dur < 0:
            raise EditError("gap is too short")
        return replace(item, dur=dur)
    if dur <= 0:
        raise EditError("edit would leave a clip with no frames")
    start = item.start + head
    # Unknown media bounds: allow only ranges inside what the clip already uses.
    low, high = item.avail or (item.start, item.start + item.dur)
    if start < low or start + dur > high:
        raise EditError("not enough source handle")
    return replace(item, start=start, dur=dur)


def _clean(items) -> list[Item]:
    return [i for i in items if i.dur > 0]


def roll(items, left: int, delta: int) -> list[Item]:
    _int(delta)
    out = list(items)
    a, b = _at(out, left), _at(out, left + 1)
    out[left], out[left + 1] = _reshape(a, tail=delta), _reshape(b, head=delta)
    return _clean(out)


def slip(items, i: int, delta: int) -> list[Item]:
    _int(delta)
    out = list(items)
    out[i] = _reshape(_clip(out, i), head=delta, tail=delta)
    return out


def slide(items, i: int, delta: int) -> list[Item]:
    _int(delta)
    _clip(items, i)
    out = list(items)
    prev, nxt = _at(out, i - 1), _at(out, i + 1)
    out[i - 1], out[i + 1] = _reshape(prev, tail=delta), _reshape(nxt, head=delta)
    return _clean(out)


def ripple_trim(items, i: int, edge: str, delta: int) -> list[Item]:
    """delta moves that edge in source time; later items shift with the new length."""
    _int(delta)
    if edge not in ("head", "tail"):
        raise EditError("edge must be 'head' or 'tail'")
    out = list(items)
    out[i] = _reshape(_clip(out, i), **{edge: delta})
    return out


def _split(items, at: int) -> tuple[list[Item], list[Item]]:
    left, cursor = [], 0
    for n, item in enumerate(items):
        if at <= cursor:
            return left, list(items[n:])
        if at < cursor + item.dur:
            cut = at - cursor
            head = replace(item, dur=cut)
            tail = replace(item, dur=item.dur - cut,
                           start=item.start if item.gap else item.start + cut)
            return left + [head], [tail, *items[n + 1:]]
        left.append(item)
        cursor += item.dur
    if at > cursor:
        left.append(Item(at - cursor))
    return left, []


def _check_new(at: int, new: Item) -> None:
    _int(at, new.dur, new.start)
    if at < 0 or new.gap or new.dur <= 0:
        raise EditError("need a position >= 0 and a non-empty clip")
    _reshape(new)


def insert(items, at: int, new: Item) -> list[Item]:
    _check_new(at, new)
    left, right = _split(items, at)
    return left + [new] + right


def overwrite(items, at: int, new: Item) -> list[Item]:
    _check_new(at, new)
    left, rest = _split(items, at)
    _, right = _split(rest, new.dur)
    return left + [new] + (right if right else [])
