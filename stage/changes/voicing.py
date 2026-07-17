"""Voice leading: realize chords as MIDI notes that move smoothly.

A pianist doesn't jump to root position on every chord; each voice
walks to the nearest chord tone of the next chord. This module does
the same with a greedy nearest-note assignment, which keeps every
voice within a tritone of where it just was.
"""

from __future__ import annotations

from changes.theory import Chord

LOW = 48   # C3 - floor of the voicing register
HIGH = 79  # G5 - ceiling of the voicing register
_ANCHOR = 60  # middle C, where the first voicing gathers


def _nearest_realization(pc: int, target: int) -> int:
    """The MIDI note with pitch class `pc` closest to `target`, in range."""
    candidates = [n for n in range(LOW, HIGH + 1) if n % 12 == pc]
    return min(candidates, key=lambda n: (abs(n - target), n))


def initial_voicing(chord: Chord) -> list[int]:
    """A compact first voicing gathered around middle C."""
    return sorted(_nearest_realization(pc, _ANCHOR) for pc in chord.pitch_classes)


def next_voicing(previous: list[int], chord: Chord) -> list[int]:
    """Move each voice to the nearest unclaimed tone of the next chord.

    Greedy assignment: voices claim chord tones in order of how little
    they would have to move. Every pitch class has a realization within
    6 semitones of any note, so no voice ever leaps more than a tritone
    (except when squeezed at the register edges).
    """
    remaining = list(chord.pitch_classes)
    assignment: dict[int, int] = {}  # voice index -> midi note

    # Rank all (voice, pc) pairs by movement cost, then assign greedily.
    pairs = sorted(
        ((abs(_nearest_realization(pc, prev) - prev), vi, pc)
         for vi, prev in enumerate(previous)
         for pc in set(remaining)),
        key=lambda t: (t[0], t[1], t[2]),
    )
    for _cost, vi, pc in pairs:
        if vi in assignment or pc not in remaining:
            continue
        assignment[vi] = _nearest_realization(pc, previous[vi])
        remaining.remove(pc)
        if len(assignment) == len(previous):
            break

    return sorted(assignment[vi] for vi in range(len(previous)))


def voice_lead(chords: list[Chord]) -> list[list[int]]:
    """Realize a chord sequence as smoothly connected four-voice voicings."""
    if not chords:
        return []
    voicings = [initial_voicing(chords[0])]
    for chord in chords[1:]:
        voicings.append(next_voicing(voicings[-1], chord))
    return voicings


def total_movement(a: list[int], b: list[int]) -> int:
    """Sum of semitone distances between two same-size voicings."""
    return sum(abs(x - y) for x, y in zip(sorted(a), sorted(b)))
