"""The composer: seeded, grammar-driven jazz chord progressions.

A progression is a walk through functional harmony. We move between
scale degrees with weights a rhythm section would recognize (ii pulls
to V, V pulls to I), then decorate the chart: secondary dominants
ahead of minor-seventh chords, tritone substitutions on dominants.
The final two bars are always a cadence home.

Everything is deterministic for a given (key, bars, seed).
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field

from changes.theory import (
    Chord,
    diatonic_chord,
    note_name,
    pitch_class,
    secondary_dominant,
    tritone_substitute,
)
from changes.voicing import voice_lead

# Weighted moves between major-key scale degrees. Read: "from degree K,
# go to degree D with weight W." Tonic wanders; predominants converge
# on the dominant; the dominant goes home (or takes the deceptive exit).
_MOVES: dict[int, list[tuple[int, int]]] = {
    1: [(6, 3), (2, 3), (4, 2), (3, 1)],
    2: [(5, 5), (3, 1)],
    3: [(6, 3), (4, 2), (2, 1)],
    4: [(5, 3), (2, 2), (1, 1), (7, 1)],
    5: [(1, 5), (6, 1), (3, 1)],
    6: [(2, 4), (4, 2), (5, 1)],
    7: [(1, 3), (3, 1)],
}

_SUBSTITUTION_CHANCE = 0.3  # tritone-sub a dominant
_SECONDARY_DOMINANT_CHANCE = 0.25  # dominant approach into a m7 chord


@dataclass(frozen=True)
class Song:
    """A finished chart: title, key, chords (one per bar), and voicings.

    voicings[i] is the four-voice MIDI realization of chords[i], chosen
    for smooth movement from voicings[i - 1].
    """

    title: str
    key: int
    seed: int
    chords: tuple[Chord, ...]
    voicings: tuple[tuple[int, ...], ...] = field(default=())

    @property
    def key_name(self) -> str:
        return note_name(self.key)

    def leadsheet(self, bars_per_line: int = 4) -> str:
        """Render the chart as text, four bars to a line."""
        lines = []
        for start in range(0, len(self.chords), bars_per_line):
            row = self.chords[start : start + bars_per_line]
            lines.append("| " + " | ".join(f"{c.symbol:8}" for c in row) + " |")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        """A plain-data view for renderers, players, and other voices."""
        return {
            "title": self.title,
            "key": self.key_name,
            "seed": self.seed,
            "bars": [
                {
                    "symbol": chord.symbol,
                    "root": note_name(chord.root),
                    "quality": chord.quality,
                    "pitch_classes": list(chord.pitch_classes),
                    "voicing": list(self.voicings[i]) if self.voicings else None,
                }
                for i, chord in enumerate(self.chords)
            ],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)


# Two-word titles assembled from the seed, in the grand tradition of
# fake-book names that almost mean something.
_TITLE_A = ["Blue", "Round", "Solar", "Velvet", "Crooked", "Midnight", "Paper", "Slow", "Copper", "Half"]
_TITLE_B = ["Doorway", "Monday", "Orbit", "Staircase", "Lantern", "Detour", "Sparrow", "Nocturne", "Alibi", "Corners"]


def _walk_degrees(bars: int, rng: random.Random) -> list[int]:
    """Walk the functional-harmony graph for `bars` bars.

    Starts on the tonic and ends with a ii-V-I (or V-I for tiny forms),
    so the tune always leaves home and always gets back.
    """
    if bars < 4:
        raise ValueError("a tune needs at least 4 bars")

    cadence = [2, 5, 1] if bars >= 5 else [5, 1]
    body_len = bars - len(cadence)

    degrees = [1]
    while len(degrees) < body_len:
        options, weights = zip(*_MOVES[degrees[-1]])
        degrees.append(rng.choices(options, weights=weights, k=1)[0])
    return degrees + cadence


def _decorate(key: int, degrees: list[int], rng: random.Random) -> list[Chord]:
    """Turn scale degrees into chords, with dominant-flavored surprises.

    Decorations never touch the final two bars: the cadence stays honest
    except that its V7 may be tritone-substituted, which preserves the
    guide tones anyway.
    """
    chords = [diatonic_chord(key, degree) for degree in degrees]

    # Secondary dominants: replace the chord *before* a m7 chord with
    # that chord's V7 (classic "V7 of ii" moves). Skip the cadence.
    for i in range(1, len(chords) - 2):
        if chords[i + 1].quality == "m7" and rng.random() < _SECONDARY_DOMINANT_CHANCE:
            chords[i] = secondary_dominant(chords[i + 1])

    # Tritone substitutions on any dominant except the very last chord's
    # approach... actually including it: the sub V7 resolves just as hard.
    for i in range(len(chords) - 1):
        if chords[i].quality == "7" and rng.random() < _SUBSTITUTION_CHANCE:
            chords[i] = tritone_substitute(chords[i])

    return chords


def compose(key: str | int = "C", bars: int = 16, seed: int | None = None) -> Song:
    """Compose a deterministic jazz chart.

    Args:
        key: tonic as a note name ('Bb') or pitch class (10).
        bars: length of the form; 4 minimum, 16 is a classic half-chorus.
        seed: RNG seed; omitted means a random tune (but the Song records
            the seed it used, so any tune can be recalled).
    """
    tonic = pitch_class(key) if isinstance(key, str) else key % 12
    if seed is None:
        seed = random.randrange(2**32)
    rng = random.Random(seed)

    title = f"{rng.choice(_TITLE_A)} {rng.choice(_TITLE_B)}"
    degrees = _walk_degrees(bars, rng)
    chords = _decorate(tonic, degrees, rng)
    voicings = voice_lead(chords)

    return Song(
        title=title,
        key=tonic,
        seed=seed,
        chords=tuple(chords),
        voicings=tuple(tuple(v) for v in voicings),
    )
