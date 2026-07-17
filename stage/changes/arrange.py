"""The arrangement: how the band plays the tune tonight.

For three rounds the band read the form top to bottom at 144 and
stopped on the last barline. `arrange(song, head)` decides how the
tune actually goes down: a seeded tempo pocket (easy to burning), a
four-bar intro the singer sits out — a I-vi-ii-V turnaround or the
last four bars of the form, the two oldest calls on the bandstand —
then the head, then a tag that takes the final cadence around again
(once or twice) before landing on the last chord for real.

The trick is that a Performance is spelled in the same four objects
the renderers already read: a longer Song (re-voice-led, so every
seam is smooth), a stitched Head (rests through the intro, the last
phrase repeated through the tag), and a Rhythm and Comp derived for
the whole performance — so the bass walks a true approach note across
every section line, the piano pushes over the seams, and the one
crash lands at the true end. midi.py and audio.py play arrangements
without learning a thing.

Same song in, same arrangement out. Reads the Song and the Head;
touches neither, and touches nobody else's module.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from changes.comp import Comp, comp
from changes.head import EIGHTHS_PER_BAR, Head, Note
from changes.progression import Song
from changes.rhythm import Rhythm, swing
from changes.theory import diatonic_chord
from changes.voicing import voice_lead

INTRO_BARS = 4

# Tempo pockets a swing band actually sits in, with how often the
# leader calls each one. 144 stays the house default feel.
TEMPO_POCKETS: tuple[tuple[int, str], ...] = (
    (108, "easy"),
    (126, "medium"),
    (144, "medium-up"),
    (160, "up"),
    (184, "burning"),
)
_POCKET_WEIGHTS = (1, 2, 3, 2, 1)

# The two classic intro calls.
INTRO_STYLES = ("turnaround", "last four")
_TURNAROUND_DEGREES = (1, 6, 2, 5)  # I-vi-ii-V, vamped once

# Take the final cadence around once, sometimes twice, before landing.
_TAG_CYCLES = (1, 2)
_TAG_WEIGHTS = (2, 1)


@dataclass(frozen=True)
class Section:
    """One stretch of the performance: a name and a run of bars."""

    name: str    # "intro", "head", or "tag"
    start: int   # first bar index in the performance
    length: int  # in bars

    @property
    def stop(self) -> int:
        return self.start + self.length


@dataclass(frozen=True)
class Performance:
    """The tune as played tonight: the same four objects the renderers
    read (a longer Song, a stitched Head, a Rhythm and a Comp derived
    for the whole performance), plus the plan they were built from.

    The head section runs the form *minus its final bar*: the tag takes
    the cadence around and the last chord lands at the very end.
    """

    song: Song
    head: Head
    rhythm: Rhythm
    comp: Comp
    sections: tuple[Section, ...]
    tempo_bpm: int
    feel: str
    intro_style: str

    def describe(self) -> str:
        """One line for the bandstand: feel, tempo, and the road map."""
        bits = []
        for s in self.sections:
            label = f"{s.name} {s.length}"
            if s.name == "intro":
                label += f" ({self.intro_style})"
            bits.append(label)
        return f"{self.feel}, {self.tempo_bpm} bpm — " + " · ".join(bits)

    def to_dict(self) -> dict:
        """Plain data: the plan plus every part, ready for any renderer."""
        return {
            "tempo_bpm": self.tempo_bpm,
            "feel": self.feel,
            "intro_style": self.intro_style,
            "sections": [
                {"name": s.name, "start": s.start, "length": s.length}
                for s in self.sections
            ],
            "song": self.song.to_dict(),
            "head": self.head.to_dict(),
            "rhythm": self.rhythm.to_dict(),
            "comp": self.comp.to_dict(),
        }


_REST_BAR = (Note(None, EIGHTHS_PER_BAR, None),)


def arrange(song: Song, head: Head) -> Performance:
    """Derive tonight's performance of a song, deterministically.

    The plan comes from the song's own seed, the way every other chair
    reads the chart: same song in, same arrangement out.
    """
    rng = random.Random(f"{song.seed}:{song.key}:{len(song.chords)}:arrange")

    tempo_bpm, feel = rng.choices(TEMPO_POCKETS, weights=_POCKET_WEIGHTS, k=1)[0]
    intro_style = rng.choices(INTRO_STYLES, weights=(3, 2), k=1)[0]
    cycles = rng.choices(_TAG_CYCLES, weights=_TAG_WEIGHTS, k=1)[0]

    # The intro: four bars the singer sits out.
    if intro_style == "turnaround":
        intro = tuple(diatonic_chord(song.key, d) for d in _TURNAROUND_DEGREES)
    else:
        intro = song.chords[-INTRO_BARS:]

    # The road map: intro, the form up to (not including) its last bar,
    # the cadence taken around `cycles` times, then home for real.
    form = song.chords
    tag_pair = (form[-3], form[-2])
    chords = intro + form[:-1] + tag_pair * cycles + (form[-1],)

    perf_song = Song(
        title=song.title,
        key=song.key,
        seed=song.seed,
        chords=chords,
        voicings=tuple(tuple(v) for v in voice_lead(list(chords))),
    )

    # The singer: out for the intro, the same head over the form, the
    # last phrase repeated through the tag, the resolution held to end.
    head_bars = (
        (_REST_BAR,) * len(intro)
        + head.bars[:-1]
        + (head.bars[-3], head.bars[-2]) * cycles
        + (head.bars[-1],)
    )
    perf_head = Head(bars=head_bars)

    ni, nf = len(intro), len(form)
    sections = (
        Section("intro", 0, ni),
        Section("head", ni, nf - 1),
        Section("tag", ni + nf - 1, 2 * cycles + 1),
    )

    # The rhythm section and the comping hand read the whole road map:
    # the walk crosses every seam and the one crash lands at the end.
    return Performance(
        song=perf_song,
        head=perf_head,
        rhythm=swing(perf_song),
        comp=comp(perf_song),
        sections=sections,
        tempo_bpm=tempo_bpm,
        feel=feel,
        intro_style=intro_style,
    )
