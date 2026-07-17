"""Breath: the dynamic arc of the performance.

For four rounds the band played every bar at exactly one volume — a
player piano, not a bandstand. `shape(song)` derives a per-bar dynamic
level from the song's own seed, the way every other chair reads the
chart: a build across the form, one seeded swell where the band leans
into a phrase, and a bar-to-bar breathing wobble so no two bars sit at
precisely the same weight. Handed an arrangement's sections, the arc
learns the road map: the intro settles in under the singer's entrance,
the head builds, the top of the tag drops to a hush — the oldest ending
in the book — and the final bar is always the strongest of the night.

Levels are gains centered on 1.0. midi.py multiplies velocities by
them; audio.py multiplies amplitudes. Without a Dynamics, both
renderers' bytes are exactly as they were.

Same song in, same arc out. Reads the `Song` (and, duck-typed, the
arrangement's sections); touches nobody's module.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Iterable, Protocol

from changes.progression import Song

# Every bar but the landing lives inside these rails.
FLOOR = 0.55
CEIL = 1.05
# The final bar: past the rails, strongest of the night, always.
LANDING = 1.12

_BUILD = (0.80, 1.00)   # a bare form: mp into f across the tune
_INTRO = (0.70, 0.78)   # the band settles in before the singer
_HEAD = (0.82, 1.00)    # the head builds
_HUSH = 0.60            # the top of the tag drops away...
_TAG_TOP = 0.98         # ...and swells back toward home
_SWELL = 0.10           # one phrase the band leans into
_BREATH = 0.03          # no two bars weigh exactly the same

# Dynamic markings, oldest interface in music: level ceilings, in order.
# "f" reaches exactly to the rails, so only the landing ever reads "ff".
_MARKS = ((0.66, "p"), (0.78, "mp"), (0.90, "mf"), (CEIL, "f"))


class SectionLike(Protocol):
    """What we need from an arrangement section (see arrange.Section)."""

    name: str
    start: int
    length: int


def marking(level: float) -> str:
    """The dynamic mark a copyist would write for a level."""
    for ceiling, mark in _MARKS:
        if level <= ceiling:
            return mark
    return "ff"


@dataclass(frozen=True)
class Dynamics:
    """The dynamic arc: one gain per bar of the form (or performance)."""

    levels: tuple[float, ...]

    def level(self, bar: int) -> float:
        return self.levels[bar]

    def marks(self) -> tuple[str, ...]:
        """The arc as dynamic markings, one per bar."""
        return tuple(marking(v) for v in self.levels)

    def arc(self, bars_per_line: int = 4) -> str:
        """One line for the bandstand: markings grouped like the chart."""
        marks = self.marks()
        return " | ".join(
            " ".join(marks[i:i + bars_per_line])
            for i in range(0, len(marks), bars_per_line)
        )

    def to_dict(self) -> dict:
        """Plain data for renderers and players."""
        return {"levels": list(self.levels), "marks": list(self.marks())}


def _ramp(lo: float, hi: float, count: int) -> list[float]:
    """`count` levels from lo to hi, inclusive, evenly."""
    if count <= 0:
        return []
    if count == 1:
        return [lo]
    return [lo + (hi - lo) * i / (count - 1) for i in range(count)]


def _lean_in(levels: list[float], start: int, stop: int,
             rng: random.Random) -> None:
    """One seeded swell inside [start, stop): the band leans into a phrase.

    The hump is a half-sine two to four bars wide, seated in the middle
    half of the span so it never shadows the entrance or the ending.
    """
    span = stop - start
    if span < 8:
        return
    width = rng.randrange(2, 5)
    lo = start + span // 4
    hi = start + 3 * span // 4 - width
    pos = rng.randrange(lo, max(lo + 1, hi))
    for j in range(width):
        levels[pos + j] += _SWELL * math.sin(math.pi * (j + 1) / (width + 1))


def shape(song: Song, sections: Iterable[SectionLike] | None = None) -> Dynamics:
    """Derive the dynamic arc for a song, deterministically.

    Without sections: a build across the form with one seeded swell.
    With an arrangement's sections: the intro settles, the head builds
    (and leans into a phrase), the tag opens on a hush and swells back.
    Either way the final bar is LANDING — the strongest bar there is.
    """
    rng = random.Random(f"{song.seed}:{song.key}:{len(song.chords)}:dynamics")
    n = len(song.chords)
    levels = [1.0] * n

    if sections is None:
        levels[:] = _ramp(*_BUILD, n)
        _lean_in(levels, 0, n - 1, rng)
    else:
        plan = tuple(sections)
        for s in plan:
            if s.name == "intro":
                seg = _ramp(*_INTRO, s.length)
            elif s.name == "tag":
                seg = _ramp(_HUSH, _TAG_TOP, s.length)
            else:
                seg = _ramp(*_HEAD, s.length)
            levels[s.start:s.start + s.length] = seg
        for s in plan:
            if s.name == "head":
                _lean_in(levels, s.start, s.start + s.length, rng)

    # Breathing: every bar but the last wobbles a hair, inside the rails.
    for i in range(n - 1):
        wobble = rng.uniform(-_BREATH, _BREATH)
        levels[i] = min(CEIL, max(FLOOR, levels[i] + wobble))
    levels[-1] = LANDING

    return Dynamics(levels=tuple(round(v, 4) for v in levels))
