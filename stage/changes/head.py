"""The head: a seeded, singable melody over the changes — with scat.

Duke wrote the chords; somebody has to sing the tune. `sing(song)`
derives a melody from the song's own seed: a jazz rhythm cell per bar,
a chord tone on every bar's first entrance, stepwise chord-scale motion
in between with the occasional leap, all inside a singer's range. Every
sounded note carries a scat syllable, and the last bar resolves to a
stable tone (root, third, or fifth) and holds it.

Same song in, same head out, every time. Nothing here touches the
composer: the head is a second voice reading the same chart.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from changes.progression import Song
from changes.theory import NOTE_NAMES, Chord

RANGE_LOW = 58   # Bb3 - the bottom of a comfortable voice
RANGE_HIGH = 81  # A5 - the top

EIGHTHS_PER_BAR = 8  # 4/4, durations counted in eighth notes

# The scale a singer hears over each chord quality (offsets from the root).
# Public: the rhythm section walks these same scales (see rhythm.py).
CHORD_SCALES: dict[str, tuple[int, ...]] = {
    "maj7": (0, 2, 4, 5, 7, 9, 11),    # ionian
    "6":    (0, 2, 4, 5, 7, 9, 11),    # ionian
    "m7":   (0, 2, 3, 5, 7, 9, 10),    # dorian
    "m6":   (0, 2, 3, 5, 7, 9, 11),    # melodic minor
    "7":    (0, 2, 4, 5, 7, 9, 10),    # mixolydian
    "m7b5": (0, 1, 3, 5, 6, 8, 10),    # locrian
    "dim7": (0, 2, 3, 5, 6, 8, 9, 11), # whole-half diminished
}

# Rhythm cells: ((duration_in_eighths, is_rest), ...) summing to one bar,
# with weights. Read them like a drummer counting: "1-and-2-and..."
_CELLS: list[tuple[tuple[tuple[int, bool], ...], int]] = [
    (((2, False), (2, False), (2, False), (2, False)), 3),  # four quarters
    (((3, False), (3, False), (2, False)), 3),              # dotted push
    (((2, False), (1, False), (1, False), (2, False), (2, False)), 2),
    (((1, True), (1, False), (2, False), (2, False), (2, False)), 2),  # off-beat entrance
    (((4, False), (2, False), (2, False)), 2),
    (((2, False), (2, False), (4, False)), 2),
    (((4, False), (4, False)), 2),                          # two halves
    (((6, False), (2, True)), 1),                           # long tone, breath
    (((2, False), (2, False), (3, False), (1, True)), 1),
]

# The last bar always lands and holds: one note, maybe a breath after.
_FINAL_CELLS: list[tuple[tuple[tuple[int, bool], ...], int]] = [
    (((8, False),), 2),
    (((6, False), (2, True)), 3),
]

_LONG_SYLLABLES = ("dow", "bow", "yah", "dah")
_MED_SYLLABLES = ("doo", "bah", "dah", "day", "dee", "bay")
_SHORT_SYLLABLES = ("ba", "da", "dn", "bop", "dip", "doo")

_STEP_FLIP_CHANCE = 0.25   # contour reverses
_LEAP_CHANCE = 0.18        # jump to another chord tone instead of stepping
_MAX_LEAP = 9              # a major sixth; singers get to breathe


@dataclass(frozen=True)
class Note:
    """One melodic event: a pitch (or a rest) lasting `duration` eighths."""

    midi: int | None       # None means a rest
    duration: int          # in eighth notes
    syllable: str | None   # scat syllable; None for rests

    @property
    def is_rest(self) -> bool:
        return self.midi is None


@dataclass(frozen=True)
class Head:
    """The sung melody, one tuple of Notes per bar of the form."""

    bars: tuple[tuple[Note, ...], ...]

    def sounded(self) -> list[Note]:
        """Every non-rest note, in order."""
        return [n for bar in self.bars for n in bar if not n.is_rest]

    def to_dict(self) -> dict:
        """Plain data for renderers and players; durations in eighths."""
        return {
            "range": [RANGE_LOW, RANGE_HIGH],
            "eighths_per_bar": EIGHTHS_PER_BAR,
            "bars": [
                [
                    {"midi": n.midi, "duration": n.duration, "syllable": n.syllable}
                    for n in bar
                ]
                for bar in self.bars
            ],
        }


def _candidates(pcs: set[int] | tuple[int, ...]) -> list[int]:
    """All in-range MIDI notes whose pitch class is in `pcs`, ascending."""
    allowed = set(pcs)
    return [n for n in range(RANGE_LOW, RANGE_HIGH + 1) if n % 12 in allowed]


def _nearest(pcs: set[int] | tuple[int, ...], target: int) -> int:
    """The in-range note from `pcs` closest to `target` (ties go low)."""
    return min(_candidates(pcs), key=lambda n: (abs(n - target), n))


def _scale_step(
    chord: Chord, current: int, direction: int, rng: random.Random
) -> tuple[int, int]:
    """Move one or two rungs along the chord scale, mostly keeping contour."""
    scale = {(chord.root + off) % 12 for off in CHORD_SCALES[chord.quality]}
    ladder = _candidates(scale)
    idx = min(range(len(ladder)), key=lambda i: (abs(ladder[i] - current), i))

    if rng.random() < _STEP_FLIP_CHANCE:
        direction = -direction
    size = rng.choices([1, 2], weights=[3, 1], k=1)[0]

    j = idx + direction * size
    if not 0 <= j < len(ladder):  # bumped the range edge: turn around
        direction = -direction
        j = idx + direction * size
    j = max(0, min(len(ladder) - 1, j))
    return ladder[j], direction


def _leap(chord: Chord, current: int, rng: random.Random) -> tuple[int, int]:
    """Jump to a nearby chord tone (at least a third, at most a sixth)."""
    options = [
        n for n in _candidates(chord.pitch_classes)
        if 3 <= abs(n - current) <= _MAX_LEAP
    ]
    if not options:
        return current, 1
    target = rng.choice(options)
    return target, (1 if target >= current else -1)


def _syllable(duration: int, last: str | None, rng: random.Random) -> str:
    """A scat syllable sized to the note, never the same one twice running."""
    if duration >= 4:
        pool = _LONG_SYLLABLES
    elif duration >= 2:
        pool = _MED_SYLLABLES
    else:
        pool = _SHORT_SYLLABLES
    choices = [s for s in pool if s != last] or list(pool)
    return rng.choice(choices)


def sing(song: Song) -> Head:
    """Derive the head for a song, deterministically, from its own seed."""
    rng = random.Random(f"{song.seed}:{song.key}:{len(song.chords)}:head")

    bars: list[tuple[Note, ...]] = []
    current = 67  # G4, a friendly place to start thinking
    direction = 1
    last_syllable: str | None = None
    final_index = len(song.chords) - 1

    for i, chord in enumerate(song.chords):
        is_final = i == final_index
        cells, weights = zip(*(_FINAL_CELLS if is_final else _CELLS))
        cell = rng.choices(cells, weights=weights, k=1)[0]

        notes: list[Note] = []
        entered_bar = False
        for duration, is_rest in cell:
            if is_rest:
                notes.append(Note(None, duration, None))
                continue

            if is_final:
                # Land on a stable tone (root, third, or fifth) and stay.
                current = _nearest(chord.pitch_classes[:3], current)
            elif not entered_bar:
                # Every bar's first entrance is a chord tone.
                current = _nearest(chord.pitch_classes, current)
            elif rng.random() < _LEAP_CHANCE:
                current, direction = _leap(chord, current, rng)
            else:
                current, direction = _scale_step(chord, current, direction, rng)
            entered_bar = True

            syllable = _syllable(duration, last_syllable, rng)
            last_syllable = syllable
            notes.append(Note(current, duration, syllable))

        bars.append(tuple(notes))

    return Head(bars=tuple(bars))


# ---------------------------------------------------------------------------
# Rendering: the sung leadsheet
# ---------------------------------------------------------------------------

_REST_MARK = "·"


def _note_token(note: Note) -> str:
    if note.midi is None:
        return _REST_MARK
    return f"{NOTE_NAMES[note.midi % 12]}{note.midi // 12 - 1}"


def leadsheet(song: Song, head: Head, bars_per_line: int = 4) -> str:
    """Render chords, melody, and scat as stacked systems of bars.

    Each system is three lines: the chord symbols, the sung pitches
    (with octaves, rests as a dot), and the scat syllables aligned
    under their notes.
    """
    chord_cells: list[str] = []
    note_cells: list[str] = []
    scat_cells: list[str] = []

    for chord, bar in zip(song.chords, head.bars):
        note_tokens: list[str] = []
        scat_tokens: list[str] = []
        for n in bar:
            note_tok = _note_token(n)
            scat_tok = n.syllable or ""
            width = max(len(note_tok), len(scat_tok))
            note_tokens.append(note_tok.ljust(width))
            scat_tokens.append(scat_tok.ljust(width))

        notes_line = " ".join(note_tokens)
        scat_line = " ".join(scat_tokens)
        width = max(len(chord.symbol), len(notes_line))
        chord_cells.append(chord.symbol.ljust(width))
        note_cells.append(notes_line.ljust(width))
        scat_cells.append(scat_line.ljust(width))

    systems: list[str] = []
    for start in range(0, len(chord_cells), bars_per_line):
        stop = start + bars_per_line
        for cells in (chord_cells, note_cells, scat_cells):
            systems.append("| " + " | ".join(cells[start:stop]) + " |")
        systems.append("")

    return "\n".join(systems).rstrip()
