"""The comping hand: seeded piano rhythms on the voicings.

For two rounds the piano held every voicing for a whole bar — a pad,
not a pianist. `comp(song)` fixes the feel: each bar gets a comp cell
(Charleston figures, off-beat jabs, half-note pads) chosen from the
song's own seed, and sometimes the piano *pushes* — it anticipates the
next chord on the "and of four," striking the coming voicing an eighth
early and tying it over the barline, the oldest trick in the comping
book. A pushed-into bar waits for the tie to release before it plays
again, so the hands never tangle. The final bar is a whole note, let
ring, home.

Same song in, same comping out. Nothing here touches the composer, the
singer, or the rhythm section: the comping hand reads the same chart.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from changes.progression import Song

EIGHTHS_PER_BAR = 8  # 4/4, positions and durations counted in eighths

# Comp cells: ((eighth, duration), ...) with weights. Positions are
# eighth-grid points in the bar; odd positions are the swung "ands."
# Read them like a pianist's right ear: "1... and-of-2" is a Charleston.
_CELLS: list[tuple[tuple[tuple[int, int], ...], int]] = [
    (((0, 3), (3, 3)), 3),          # the Charleston: 1, and-of-2
    (((0, 3), (3, 5)), 2),          # Charleston, second hit held home
    (((0, 4), (4, 4)), 2),          # two half notes, a pad
    (((2, 1), (6, 1)), 2),          # dry jabs on 2 and 4, Basie-sized
    (((3, 2), (6, 2)), 2),          # and-of-2, then 4: answering the ride
    (((0, 2), (4, 2), (6, 2)), 2),  # 1, 3, 4: walking the chord down
    (((1, 2), (4, 3)), 1),          # off-beat entrance, then settle
    (((0, 8),), 1),                 # one whole note: sometimes lay out
]

# Landing cells for a bar that was pushed into: the tie from the push
# rings until eighth 2, so every landing waits at least that long.
_LANDING_CELLS: list[tuple[tuple[tuple[int, int], ...], int]] = [
    (((4, 4),), 3),                 # let it ring, answer on 3
    (((2, 2), (4, 4)), 2),          # restate on 2, settle on 3
    (((3, 3), (6, 2)), 2),          # and-of-2, then 4
    (((2, 1), (4, 2), (6, 2)), 1),  # brush 2, walk out
]

_PUSH_CHANCE = 0.35   # anticipate the next chord on the and-of-four
_PUSH_EIGHTH = 7      # the "and of four"
_PUSH_DURATION = 3    # ties over the barline, releasing at eighth 2


@dataclass(frozen=True)
class CompHit:
    """One piano strike: a voicing sounded at a grid point in its bar.

    `chord` is the index of the chord (and voicing) being played. It is
    the bar's own index for every ordinary hit; a push carries the
    *next* bar's index, sounded at eighth 7 and tied over the barline.
    """

    eighth: int     # position within the bar, 0..7
    duration: int   # in eighths; a push's duration crosses the barline
    chord: int      # index into song.chords / song.voicings
    accent: bool    # syncopated hits and pushes get the push

    @property
    def is_push(self) -> bool:
        return self.eighth + self.duration > EIGHTHS_PER_BAR


@dataclass(frozen=True)
class Comp:
    """The comping chart: one tuple of CompHits per bar of the form."""

    bars: tuple[tuple[CompHit, ...], ...]

    def hits(self) -> list[tuple[int, CompHit]]:
        """Every (bar_index, hit), in playing order."""
        return [(i, h) for i, bar in enumerate(self.bars) for h in bar]

    def to_dict(self) -> dict:
        """Plain data for renderers and players; durations in eighths."""
        return {
            "eighths_per_bar": EIGHTHS_PER_BAR,
            "bars": [
                [
                    {
                        "eighth": h.eighth,
                        "duration": h.duration,
                        "chord": h.chord,
                        "accent": h.accent,
                    }
                    for h in bar
                ]
                for bar in self.bars
            ],
        }


def _accented(eighth: int) -> bool:
    """Syncopated strikes — the swung 'ands' — lean in."""
    return eighth % 2 == 1


def _bar_hits(cell: tuple[tuple[int, int], ...], chord: int) -> list[CompHit]:
    return [CompHit(e, d, chord, _accented(e)) for e, d in cell]


def comp(song: Song) -> Comp:
    """Derive the piano comping for a song, deterministically."""
    rng = random.Random(f"{song.seed}:{song.key}:{len(song.chords)}:comp")

    bars: list[tuple[CompHit, ...]] = []
    pushed_into = False
    final = len(song.chords) - 1

    for i in range(len(song.chords)):
        if i == final:
            # The last chord is a whole note, let ring: home.
            bars.append((CompHit(0, EIGHTHS_PER_BAR, i, True),))
            break

        pool = _LANDING_CELLS if pushed_into else _CELLS
        cells, weights = zip(*pool)
        cell = rng.choices(cells, weights=weights, k=1)[0]
        hits = _bar_hits(cell, i)

        # Maybe push: strike the *next* voicing on the and-of-four and
        # tie it over the barline. Only when this bar's own hits have
        # cleared the grid point, and never out of the second-to-last
        # bar — the final chord arrives on its own downbeat.
        pushed_into = False
        room = max(e + d for e, d in cell) <= _PUSH_EIGHTH
        if i < final - 1 and room and rng.random() < _PUSH_CHANCE:
            hits.append(CompHit(_PUSH_EIGHTH, _PUSH_DURATION, i + 1, True))
            pushed_into = True

        bars.append(tuple(hits))

    return Comp(bars=tuple(bars))
