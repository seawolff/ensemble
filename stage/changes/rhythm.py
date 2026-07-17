"""The rhythm section: a walking bass and swing drums behind the singer.

`swing(song)` derives both from the song's own seed, the way the head
does: same song in, same groove out. The bass walks quarter notes —
every bar enters on the chord's root, strides through the chord scale
toward the next bar, and beat four is a real approach note (chromatic
from either side, or a fifth away) that resolves into the next downbeat.
The last bar lands on the final root and holds it, home.

The drums play time, not fills: the classic ride pattern every bar,
hi-hat pedal on two and four, a feathered kick, and seeded snare
comping on the off-beats. The final bar is a crash and a kick, let ring.

Nothing here touches the composer or the singer: the rhythm section is
two more voices reading the same chart.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from changes.head import CHORD_SCALES
from changes.progression import Song
from changes.theory import Chord

BASS_LOW = 28   # E1 - the low E of an upright
BASS_HIGH = 55  # G3 - the top of the walking register

EIGHTHS_PER_BAR = 8  # 4/4, durations counted in eighth notes

# General MIDI percussion notes (channel 10) for every drum we name.
DRUM_NOTES: dict[str, int] = {
    "kick": 36,
    "snare": 38,
    "hat": 44,    # pedal hi-hat
    "crash": 49,
    "ride": 51,
}

# The ride pattern, in eighth-grid positions: "1, 2, 2-and, 3, 4, 4-and".
RIDE_PATTERN = (0, 2, 3, 4, 6, 7)
_RIDE_ACCENTS = {2, 6}          # beats two and four get the push
HAT_PATTERN = (2, 6)            # pedal hat on two and four
KICK_PATTERN = (0, 4)           # feathered: felt, barely heard

_RIDE_VELOCITY = 78
_RIDE_ACCENT = 90
_HAT_VELOCITY = 68
_KICK_VELOCITY = 42             # feathering, not stomping
_SNARE_CHANCE = 0.18            # per off-beat, per bar
_SNARE_VELOCITIES = (52, 75)    # comping sits under the ride

# Approach-note choices for beat four: (semitones from the predicted
# next downbeat, weight). Chromatic neighbors lead; fifths answer.
_APPROACHES = ((-1, 3), (1, 3), (7, 2), (-5, 2))

_JITTER = (-1, 0, 0, 1)         # the walk strides evenly, mostly


@dataclass(frozen=True)
class BassNote:
    """One bass event: a pitch lasting `duration` eighth notes."""

    midi: int
    duration: int


@dataclass(frozen=True)
class Hit:
    """One drum event at an eighth-grid position within its bar."""

    eighth: int
    drum: str       # a key of DRUM_NOTES
    velocity: int


@dataclass(frozen=True)
class Rhythm:
    """The rhythm section's chart: bass and drums, one tuple per bar."""

    bass: tuple[tuple[BassNote, ...], ...]
    drums: tuple[tuple[Hit, ...], ...]

    def bass_line(self) -> list[BassNote]:
        """Every bass note, in order."""
        return [n for bar in self.bass for n in bar]

    def to_dict(self) -> dict:
        """Plain data for renderers and players; durations in eighths."""
        return {
            "range": [BASS_LOW, BASS_HIGH],
            "eighths_per_bar": EIGHTHS_PER_BAR,
            "drum_notes": dict(DRUM_NOTES),
            "bass": [
                [{"midi": n.midi, "duration": n.duration} for n in bar]
                for bar in self.bass
            ],
            "drums": [
                [
                    {"eighth": h.eighth, "drum": h.drum, "velocity": h.velocity}
                    for h in bar
                ]
                for bar in self.drums
            ],
        }


# ---------------------------------------------------------------------------
# The bass
# ---------------------------------------------------------------------------

def _nearest_bass(pc: int, target: int) -> int:
    """The in-register MIDI note with pitch class `pc` closest to `target`."""
    candidates = [n for n in range(BASS_LOW, BASS_HIGH + 1) if n % 12 == pc]
    return min(candidates, key=lambda n: (abs(n - target), n))


def _ladder(chord: Chord) -> list[int]:
    """Every in-register note of the chord's scale, ascending."""
    pcs = {(chord.root + off) % 12 for off in CHORD_SCALES[chord.quality]}
    return [n for n in range(BASS_LOW, BASS_HIGH + 1) if n % 12 in pcs]


def _approach(next_root_pc: int, from_note: int, rng: random.Random) -> int:
    """Beat four: a note that pulls into the next bar's downbeat.

    Predict where the next root will land, then lean on it — a half step
    from either side, or a fifth away (the dominant's pull). Whatever we
    pick, the actual landing note (nearest realization of the root to
    our approach) ends up 1, 5, or 7 semitones away: a real resolution.
    """
    predicted = _nearest_bass(next_root_pc, from_note)
    options = [
        (predicted + delta, weight)
        for delta, weight in _APPROACHES
        if BASS_LOW <= predicted + delta <= BASS_HIGH
    ]
    notes, weights = zip(*options)
    return rng.choices(notes, weights=weights, k=1)[0]


def _walk_middle(
    chord: Chord, root_note: int, approach: int, rng: random.Random
) -> list[int]:
    """Beats two and three: even strides along the chord scale.

    The walk heads from the root toward the approach note in roughly
    equal steps, with a seeded stumble of at most one scale rung.
    """
    ladder = _ladder(chord)
    start = min(range(len(ladder)), key=lambda i: (abs(ladder[i] - root_note), i))
    goal = min(range(len(ladder)), key=lambda i: (abs(ladder[i] - approach), i))
    span = goal - start

    picks: list[int] = []
    for third in (1, 2):
        j = start + round(span * third / 3) + rng.choice(_JITTER)
        j = max(0, min(len(ladder) - 1, j))
        picks.append(ladder[j])
    return picks


def _walk(song: Song, rng: random.Random) -> tuple[tuple[BassNote, ...], ...]:
    bars: list[tuple[BassNote, ...]] = []
    current = _nearest_bass(song.chords[0].root, 40)  # gather near E2
    final_index = len(song.chords) - 1

    for i, chord in enumerate(song.chords):
        root = _nearest_bass(chord.root, current)
        if i == final_index:
            bars.append((BassNote(root, EIGHTHS_PER_BAR),))
            break
        approach = _approach(song.chords[i + 1].root, root, rng)
        two, three = _walk_middle(chord, root, approach, rng)
        bars.append(tuple(BassNote(m, 2) for m in (root, two, three, approach)))
        current = approach

    return tuple(bars)


# ---------------------------------------------------------------------------
# The drums
# ---------------------------------------------------------------------------

def _time_bar(rng: random.Random) -> tuple[Hit, ...]:
    """One bar of time: ride, hat, feathered kick, seeded snare comping."""
    hits = [
        Hit(e, "ride", _RIDE_ACCENT if e in _RIDE_ACCENTS else _RIDE_VELOCITY)
        for e in RIDE_PATTERN
    ]
    hits += [Hit(e, "hat", _HAT_VELOCITY) for e in HAT_PATTERN]
    hits += [Hit(e, "kick", _KICK_VELOCITY) for e in KICK_PATTERN]
    for e in (1, 3, 5, 7):  # the "ands": where the snare talks
        if rng.random() < _SNARE_CHANCE:
            hits.append(Hit(e, "snare", rng.randint(*_SNARE_VELOCITIES)))
    return tuple(sorted(hits, key=lambda h: (h.eighth, h.drum)))


def _final_bar() -> tuple[Hit, ...]:
    """The last bar: crash and kick together on one, let ring."""
    return (Hit(0, "crash", 98), Hit(0, "kick", 84))


def _groove(song: Song, rng: random.Random) -> tuple[tuple[Hit, ...], ...]:
    bars = [_time_bar(rng) for _ in song.chords[:-1]]
    bars.append(_final_bar())
    return tuple(bars)


# ---------------------------------------------------------------------------
# The section
# ---------------------------------------------------------------------------

def swing(song: Song) -> Rhythm:
    """Derive the rhythm section for a song, deterministically."""
    rng = random.Random(f"{song.seed}:{song.key}:{len(song.chords)}:rhythm")
    return Rhythm(bass=_walk(song, rng), drums=_groove(song, rng))
