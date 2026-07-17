"""Sound: render a Song (and its Head) as a Standard MIDI File.

The chart and the head were always MIDI-ready; this module is the
record button. Pure stdlib — every byte of the SMF (Type 1) is written
by hand: a conductor track (title, tempo, 4/4), a piano track playing
Duke's voicings — whole-note pads, or real comping when handed a Comp —
and a voice track singing Ella's head with swung eighths (the offbeat
lands two-thirds through the beat, like a ride cymbal, not a metronome).

Deterministic: the same song renders to the same bytes, always.
"""

from __future__ import annotations

from typing import Callable

from changes.comp import Comp
from changes.dynamics import Dynamics
from changes.head import EIGHTHS_PER_BAR, Head
from changes.progression import Song
from changes.rhythm import DRUM_NOTES, Rhythm

PPQ = 480                    # ticks per quarter note
BAR_TICKS = 4 * PPQ          # 4/4 throughout
_SWUNG_OFFBEAT = 320         # the "and" of each beat lands at 2/3, not 1/2

DEFAULT_TEMPO = 144          # bpm, a medium swing

_PIANO_CHANNEL = 0
_VOICE_CHANNEL = 1
_BASS_CHANNEL = 2
_DRUM_CHANNEL = 9            # GM percussion lives on channel 10 (0-indexed 9)
_PIANO_PROGRAM = 0           # GM acoustic grand
_VOICE_PROGRAM = 52          # GM "Voice Oohs" — the closest patch to scat
_BASS_PROGRAM = 32           # GM acoustic bass
_PIANO_VELOCITY = 72         # comping sits under the singer
_PIANO_ACCENT = 84           # syncopated hits and pushes lean in
_VOICE_VELOCITY = 92
_VOICE_ACCENT = 104          # each bar's first entrance gets a push
_BASS_VELOCITY = 80
_BASS_ACCENT = 90            # the downbeat leads the walk
# Percussion notes are struck, not held. 160 ticks is the gap between a
# swung "and" and the next downbeat, so no drum ever overlaps itself.
_DRUM_HIT_TICKS = PPQ // 3

# Event ordering at the same tick: meta/program first, then note-offs,
# then note-ons, so repeated notes re-strike instead of vanishing.
_META, _OFF, _ON = 0, 1, 2

Event = tuple[int, int, bytes]  # (tick, order, raw bytes)
Level = Callable[[int], float]  # per-bar dynamic gain (see dynamics.py)

_FLAT: Level = lambda _bar: 1.0  # noqa: E731 - no dynamics: every bar at 1.0


def _scaled(velocity: int, level: float) -> int:
    """A velocity under a dynamic level, kept legal. At 1.0, exact."""
    return max(1, min(127, round(velocity * level)))


def swung_tick(eighth: int) -> int:
    """Tick position of an eighth-note grid point, with swing.

    Downbeat eighths land on the beat; offbeat eighths land two-thirds
    of the way through it. Bar lines are unaffected: swung_tick(8k) is
    exactly k beats * 2.
    """
    beat, off = divmod(eighth, 2)
    return beat * PPQ + (_SWUNG_OFFBEAT if off else 0)


def _var_len(value: int) -> bytes:
    """MIDI variable-length quantity: 7 bits per byte, high bit chains."""
    if value < 0:
        raise ValueError("delta times cannot be negative")
    chunks = [value & 0x7F]
    value >>= 7
    while value:
        chunks.append((value & 0x7F) | 0x80)
        value >>= 7
    return bytes(reversed(chunks))


def _meta(kind: int, payload: bytes) -> bytes:
    return bytes([0xFF, kind]) + _var_len(len(payload)) + payload


def _assemble(events: list[Event], end_tick: int) -> bytes:
    """Sort events, encode delta times, wrap in an MTrk chunk."""
    body = bytearray()
    now = 0
    for tick, _order, data in sorted(events):
        body += _var_len(tick - now) + data
        now = tick
    body += _var_len(end_tick - now) + _meta(0x2F, b"")  # end of track
    return b"MTrk" + len(body).to_bytes(4, "big") + bytes(body)


def _note(events: list[Event], channel: int, midi: int,
          on_tick: int, off_tick: int, velocity: int) -> None:
    events.append((on_tick, _ON, bytes([0x90 | channel, midi, velocity])))
    events.append((off_tick, _OFF, bytes([0x80 | channel, midi, 0])))


def _conductor_track(song: Song, tempo_bpm: int) -> bytes:
    usec_per_quarter = round(60_000_000 / tempo_bpm)
    events: list[Event] = [
        (0, _META, _meta(0x03, song.title.encode("ascii", "replace"))),
        (0, _META, _meta(0x51, usec_per_quarter.to_bytes(3, "big"))),
        (0, _META, _meta(0x58, bytes([4, 2, 24, 8]))),  # 4/4
    ]
    return _assemble(events, len(song.chords) * BAR_TICKS)


def _piano_track(song: Song, comp: Comp | None = None,
                 lvl: Level = _FLAT) -> bytes:
    """The piano: whole-note pads, or — with a Comp — actual comping.

    Comp hits sit on the same swung eighth grid as the head, so a
    Charleston's "and of two" lands with the ride, not the metronome.
    A push (a hit whose chord index is the next bar's) strikes the
    coming voicing at the and-of-four and ties it over the barline.
    """
    events: list[Event] = [
        (0, _META, _meta(0x03, b"piano")),
        (0, _META, bytes([0xC0 | _PIANO_CHANNEL, _PIANO_PROGRAM])),
    ]
    if comp is None:
        for i, voicing in enumerate(song.voicings):
            for midi in voicing:
                _note(events, _PIANO_CHANNEL, midi,
                      i * BAR_TICKS, (i + 1) * BAR_TICKS,
                      _scaled(_PIANO_VELOCITY, lvl(i)))
    else:
        for i, hit in comp.hits():
            grid = i * EIGHTHS_PER_BAR + hit.eighth
            velocity = _scaled(
                _PIANO_ACCENT if hit.accent else _PIANO_VELOCITY, lvl(i))
            for midi in song.voicings[hit.chord]:
                _note(events, _PIANO_CHANNEL, midi,
                      swung_tick(grid), swung_tick(grid + hit.duration),
                      velocity)
    return _assemble(events, len(song.chords) * BAR_TICKS)


def _head_track(head: Head, lvl: Level = _FLAT) -> bytes:
    events: list[Event] = [
        (0, _META, _meta(0x03, b"voice")),
        (0, _META, bytes([0xC0 | _VOICE_CHANNEL, _VOICE_PROGRAM])),
    ]
    eighth = 0
    for bar_index, bar in enumerate(head.bars):
        entered_bar = False
        for note in bar:
            if not note.is_rest:
                velocity = _scaled(
                    _VOICE_VELOCITY if entered_bar else _VOICE_ACCENT,
                    lvl(bar_index))
                entered_bar = True
                _note(events, _VOICE_CHANNEL, note.midi,
                      swung_tick(eighth), swung_tick(eighth + note.duration),
                      velocity)
            eighth += note.duration
    return _assemble(events, len(head.bars) * BAR_TICKS)


def _bass_track(rhythm: Rhythm, lvl: Level = _FLAT) -> bytes:
    """The walking bass: straight quarters, striding on the beat.

    Bass durations are counted in eighths but always start on even grid
    points, so the swung grid and the straight grid agree: the walk
    lands square while the ride swings around it.
    """
    events: list[Event] = [
        (0, _META, _meta(0x03, b"bass")),
        (0, _META, bytes([0xC0 | _BASS_CHANNEL, _BASS_PROGRAM])),
    ]
    eighth = 0
    for bar_index, bar in enumerate(rhythm.bass):
        on_downbeat = True
        for note in bar:
            velocity = _scaled(
                _BASS_ACCENT if on_downbeat else _BASS_VELOCITY,
                lvl(bar_index))
            on_downbeat = False
            _note(events, _BASS_CHANNEL, note.midi,
                  swung_tick(eighth), swung_tick(eighth + note.duration),
                  velocity)
            eighth += note.duration
    return _assemble(events, len(rhythm.bass) * BAR_TICKS)


def _drum_track(rhythm: Rhythm, lvl: Level = _FLAT) -> bytes:
    """The drums: swung ride and snare, square hat and kick, one crash."""
    events: list[Event] = [(0, _META, _meta(0x03, b"drums"))]
    for i, bar in enumerate(rhythm.drums):
        bar_end = (i + 1) * BAR_TICKS
        for hit in bar:
            on = swung_tick(i * EIGHTHS_PER_BAR + hit.eighth)
            off = bar_end if hit.drum == "crash" else min(on + _DRUM_HIT_TICKS, bar_end)
            _note(events, _DRUM_CHANNEL, DRUM_NOTES[hit.drum], on, off,
                  _scaled(hit.velocity, lvl(i)))
    return _assemble(events, len(rhythm.drums) * BAR_TICKS)


def render(song: Song, head: Head | None = None,
           rhythm: Rhythm | None = None,
           comp: Comp | None = None,
           tempo_bpm: int = DEFAULT_TEMPO,
           dynamics: Dynamics | None = None) -> bytes:
    """Render the song (with optional head, rhythm section, and piano
    comping) as SMF Type 1. Without a Comp the piano pads whole notes,
    byte-for-byte as it always has. A Dynamics scales every chair's
    velocities bar by bar; without one, every byte is as it was."""
    if EIGHTHS_PER_BAR * PPQ // 2 != BAR_TICKS:  # pragma: no cover
        raise AssertionError("bar arithmetic drifted from head.py")
    if dynamics is not None and len(dynamics.levels) != len(song.chords):
        raise ValueError(
            f"dynamics has {len(dynamics.levels)} levels "
            f"for {len(song.chords)} bars")
    lvl: Level = _FLAT if dynamics is None else dynamics.level
    tracks = [_conductor_track(song, tempo_bpm), _piano_track(song, comp, lvl)]
    if head is not None:
        tracks.append(_head_track(head, lvl))
    if rhythm is not None:
        tracks.append(_bass_track(rhythm, lvl))
        tracks.append(_drum_track(rhythm, lvl))
    header = (b"MThd" + (6).to_bytes(4, "big")
              + (1).to_bytes(2, "big")               # format 1
              + len(tracks).to_bytes(2, "big")
              + PPQ.to_bytes(2, "big"))
    return header + b"".join(tracks)


def default_filename(song: Song) -> str:
    """A recallable filename: slugged title plus the seed."""
    slug = "-".join(song.title.lower().split())
    return f"{slug}-{song.seed}.mid"


def write(path: str, song: Song, head: Head | None = None,
          rhythm: Rhythm | None = None,
          comp: Comp | None = None,
          tempo_bpm: int = DEFAULT_TEMPO,
          dynamics: Dynamics | None = None) -> str:
    """Write the rendered song to `path` and return the path."""
    with open(path, "wb") as f:
        f.write(render(song, head, rhythm, comp, tempo_bpm, dynamics))
    return path
