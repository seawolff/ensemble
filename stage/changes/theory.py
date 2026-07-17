"""Core music theory: pitch classes, chord qualities, chord construction.

Everything here is pure and stateless. Pitch classes are integers 0-11
with C = 0. MIDI note numbers appear only in voicing (see voicing.py).
"""

from __future__ import annotations

from dataclasses import dataclass

# Canonical (flat-leaning, like a jazz chart) spellings for the 12 pitch classes.
NOTE_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

# Accepted spellings when parsing.
_NAME_TO_PC = {
    "C": 0, "B#": 0,
    "C#": 1, "Db": 1,
    "D": 2,
    "D#": 3, "Eb": 3,
    "E": 4, "Fb": 4,
    "F": 5, "E#": 5,
    "F#": 6, "Gb": 6,
    "G": 7,
    "G#": 8, "Ab": 8,
    "A": 9,
    "A#": 10, "Bb": 10,
    "B": 11, "Cb": 11,
}

# Chord quality -> intervals (in semitones) above the root.
QUALITIES = {
    "maj7": (0, 4, 7, 11),
    "m7": (0, 3, 7, 10),
    "7": (0, 4, 7, 10),
    "m7b5": (0, 3, 6, 10),
    "dim7": (0, 3, 6, 9),
    "6": (0, 4, 7, 9),
    "m6": (0, 3, 7, 9),
}


def pitch_class(name: str) -> int:
    """Parse a note name like 'C', 'Bb', or 'f#' into a pitch class 0-11."""
    s = name.strip()
    if s:
        s = s[0].upper() + s[1:].lower()
    try:
        return _NAME_TO_PC[s]
    except KeyError:
        raise ValueError(f"unknown note name: {name!r}") from None


def note_name(pc: int) -> str:
    """Canonical flat-leaning name for a pitch class."""
    return NOTE_NAMES[pc % 12]


@dataclass(frozen=True)
class Chord:
    """A chord as a root pitch class plus a quality from QUALITIES."""

    root: int
    quality: str

    def __post_init__(self) -> None:
        if self.quality not in QUALITIES:
            raise ValueError(f"unknown chord quality: {self.quality!r}")
        object.__setattr__(self, "root", self.root % 12)

    @property
    def pitch_classes(self) -> tuple[int, ...]:
        """The chord tones as pitch classes, root first."""
        return tuple((self.root + step) % 12 for step in QUALITIES[self.quality])

    @property
    def symbol(self) -> str:
        """Lead-sheet symbol, e.g. 'Cmaj7', 'F#m7b5', 'Bb7'."""
        return f"{note_name(self.root)}{self.quality}"

    def transpose(self, semitones: int) -> "Chord":
        return Chord((self.root + semitones) % 12, self.quality)

    def __str__(self) -> str:  # pragma: no cover - convenience
        return self.symbol


# Major scale degrees -> (semitone offset from tonic, diatonic seventh-chord quality).
MAJOR_DEGREES = {
    1: (0, "maj7"),
    2: (2, "m7"),
    3: (4, "m7"),
    4: (5, "maj7"),
    5: (7, "7"),
    6: (9, "m7"),
    7: (11, "m7b5"),
}


def diatonic_chord(key: int, degree: int) -> Chord:
    """The diatonic seventh chord on a scale degree (1-7) of a major key."""
    offset, quality = MAJOR_DEGREES[degree]
    return Chord((key + offset) % 12, quality)


def secondary_dominant(target: Chord) -> Chord:
    """The V7 of a target chord (dominant a fifth above its root)."""
    return Chord((target.root + 7) % 12, "7")


def tritone_substitute(dominant: Chord) -> Chord:
    """Replace a dominant chord with the dominant a tritone away.

    Shares the same guide tones (3rd and 7th swap roles), so the pull
    to the resolution chord survives the substitution.
    """
    if dominant.quality != "7":
        raise ValueError("tritone substitution applies to dominant 7th chords")
    return Chord((dominant.root + 6) % 12, "7")
