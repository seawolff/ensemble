"""Air: render the band as actual sound — a WAV file, pure stdlib.

A `.mid` still needs a player; a `.wav` *is* the performance. This
module is a tiny additive synthesizer: wavetable oscillators for the
pitched voices (an oohing singer with vibrato, an electric-piano
comp, a plucked upright bass) and shaped noise for the drum kit
(ride ping and sizzle, pedal hat, snare crack, a swept-sine kick,
one long crash). Everything sits on the same swung grid as midi.py —
the offbeat lands two-thirds through the beat — and the band is
mixed to a stereo image: piano left, drums right, voice and bass
in the middle where they belong.

Deterministic: the same song renders to the same bytes, always.
Reads `Song`, `Head`, `Rhythm`, and `Comp`; touches none of them.
"""

from __future__ import annotations

import math
import random
import struct
import sys
from array import array

from changes.comp import Comp
from changes.dynamics import Dynamics
from changes.head import EIGHTHS_PER_BAR, Head
from changes.midi import DEFAULT_TEMPO
from changes.progression import Song
from changes.rhythm import Rhythm

SAMPLE_RATE = 22050          # plenty for a band whose top note is G5
CHANNELS = 2
BITS = 16
TAIL_SECONDS = 1.5           # let the final crash and chord ring out
PEAK = 0.89                  # normalize the mix to this, never clip

_SWING = 2.0 / 3.0           # the "and" of each beat, same as midi.py
_TABLE_SIZE = 2048           # power of two: phase wraps with a mask

# --------------------------------------------------------------------------
# Timbres: one wavetable per pitched instrument (harmonic amplitudes)
# --------------------------------------------------------------------------


def _wavetable(harmonics: tuple[float, ...]) -> list[float]:
    """One cycle of a harmonic stack, normalized to peak 1.0."""
    table = [0.0] * _TABLE_SIZE
    for h, amp in enumerate(harmonics, start=1):
        step = 2.0 * math.pi * h / _TABLE_SIZE
        for i in range(_TABLE_SIZE):
            table[i] += amp * math.sin(step * i)
    peak = max(abs(v) for v in table)
    return [v / peak for v in table]


_SINE = _wavetable((1.0,))                                  # drum bodies
_VOICE = _wavetable((1.0, 0.42, 0.18, 0.08))                # an "ooh"
_PIANO = _wavetable((1.0, 0.55, 0.32, 0.20, 0.12, 0.07))    # EP comp
_BASS = _wavetable((1.0, 0.50, 0.14))                       # upright pluck

# Envelope and level constants, per chair.
_VOICE_AMP, _VOICE_ATTACK, _VOICE_TAU, _VOICE_RELEASE = 0.30, 0.045, 5.0, 0.06
_PIANO_AMP, _PIANO_ATTACK, _PIANO_TAU, _PIANO_RELEASE = 0.085, 0.004, 1.3, 0.05
_BASS_AMP, _BASS_ATTACK, _BASS_TAU, _BASS_RELEASE = 0.32, 0.007, 0.55, 0.05
_ACCENT = 1.25               # accented strikes and entrances lean in

_VIB_RATE = 5.1              # Hz: a singer's vibrato...
_VIB_DEPTH = 0.02            # ...about a third of a semitone wide...
_VIB_ONSET = 0.30            # ...blooming in over the note's first moments

# Stereo seats, -1 (left) .. +1 (right). Equal-power panning.
_PIANO_PAN, _VOICE_PAN, _BASS_PAN = -0.40, 0.0, 0.10
_DRUM_PAN = {"ride": 0.50, "hat": 0.55, "snare": 0.35,
             "kick": 0.20, "crash": 0.45}


def _pan(pan: float) -> tuple[float, float]:
    angle = (pan + 1.0) * math.pi / 4.0
    return math.cos(angle), math.sin(angle)


def _hz(midi: int) -> float:
    return 440.0 * 2.0 ** ((midi - 69) / 12.0)


# --------------------------------------------------------------------------
# Deterministic noise (the drummer's raw material)
# --------------------------------------------------------------------------

_NOISE_SECONDS = 2.0
_noise_cache: dict[int, tuple[list[float], list[float]]] = {}


def _noise(rate: int) -> tuple[list[float], list[float]]:
    """(raw, bright) noise tables: bright is first-differenced (high-passed)."""
    cached = _noise_cache.get(rate)
    if cached is None:
        rng = random.Random(0x5CA7)  # scat, obviously
        raw = [rng.uniform(-1.0, 1.0) for _ in range(int(rate * _NOISE_SECONDS))]
        bright = [0.0] + [raw[i] - raw[i - 1] for i in range(1, len(raw))]
        cached = (raw, bright)
        _noise_cache[rate] = cached
    return cached


# --------------------------------------------------------------------------
# Voices: everything renders into a shared stereo float mix
# --------------------------------------------------------------------------


def _tone(left: list[float], right: list[float], rate: int,
          start: float, dur: float, freq: float, amp: float, pan: float,
          table: list[float], attack: float, tau: float, release: float,
          vibrato: bool = False) -> None:
    """One pitched note: wavetable oscillator under an attack/decay/release."""
    n0 = int(start * rate)
    total = min(int(dur * rate), len(left) - n0)
    if total <= 0:
        return
    gain_l, gain_r = _pan(pan)
    inc = freq * _TABLE_SIZE / rate
    a = max(1, int(attack * rate))
    r = max(1, int(release * rate))
    decay = math.exp(-1.0 / (tau * rate))
    vib_step = 2.0 * math.pi * _VIB_RATE / rate
    onset = max(1, int(_VIB_ONSET * rate))
    phase = 0.0
    ring = amp
    for k in range(total):
        env = ring
        if k < a:
            env *= k / a
        rem = total - k
        if rem < r:
            env *= rem / r
        v = table[int(phase) & (_TABLE_SIZE - 1)] * env
        left[n0 + k] += v * gain_l
        right[n0 + k] += v * gain_r
        ring *= decay
        if vibrato:
            depth = _VIB_DEPTH * (k / onset if k < onset else 1.0)
            phase += inc * (1.0 + depth * math.sin(vib_step * k))
        else:
            phase += inc
        if phase >= _TABLE_SIZE:
            phase -= _TABLE_SIZE


def _burst(left: list[float], right: list[float], rate: int,
           start: float, amp: float, pan: float, tau: float, dur: float,
           bright: bool, offset: float) -> None:
    """One noise burst: a drum's air. `offset` decorrelates the kit."""
    noise = _noise(rate)[1 if bright else 0]
    n0 = int(start * rate)
    skip = int(offset * rate)
    total = min(int(dur * rate), len(left) - n0, len(noise) - skip)
    if total <= 0:
        return
    gain_l, gain_r = _pan(pan)
    a = max(1, int(0.002 * rate))
    decay = math.exp(-1.0 / (tau * rate))
    ring = amp
    for k in range(total):
        env = ring * (k / a) if k < a else ring
        v = noise[skip + k] * env
        left[n0 + k] += v * gain_l
        right[n0 + k] += v * gain_r
        ring *= decay


def _kick(left: list[float], right: list[float], rate: int,
          start: float, amp: float) -> None:
    """The kick: a sine dropping from 105 Hz to 52 Hz, gone in a breath."""
    n0 = int(start * rate)
    total = min(int(0.20 * rate), len(left) - n0)
    if total <= 0:
        return
    gain_l, gain_r = _pan(_DRUM_PAN["kick"])
    sweep = max(1, int(0.035 * rate))
    decay = math.exp(-1.0 / (0.09 * rate))
    two_pi = 2.0 * math.pi
    phase = 0.0
    ring = amp
    for k in range(total):
        f = 52.0 + 53.0 * (1.0 - k / sweep) if k < sweep else 52.0
        phase += two_pi * f / rate
        v = math.sin(phase) * ring
        left[n0 + k] += v * gain_l
        right[n0 + k] += v * gain_r
        ring *= decay


def _drum(left: list[float], right: list[float], rate: int,
          start: float, drum: str, velocity: float) -> None:
    vel = velocity / 96.0
    if drum == "ride":
        _burst(left, right, rate, start, 0.11 * vel, _DRUM_PAN["ride"],
               tau=0.14, dur=0.32, bright=True, offset=0.0)
        _tone(left, right, rate, start, 0.26, 3388.0, 0.05 * vel,
              _DRUM_PAN["ride"], _SINE, attack=0.001, tau=0.09, release=0.02)
    elif drum == "hat":
        _burst(left, right, rate, start, 0.09 * vel, _DRUM_PAN["hat"],
               tau=0.035, dur=0.07, bright=True, offset=0.25)
    elif drum == "snare":
        _burst(left, right, rate, start, 0.17 * vel, _DRUM_PAN["snare"],
               tau=0.07, dur=0.15, bright=False, offset=0.5)
        _tone(left, right, rate, start, 0.07, 187.0, 0.10 * vel,
              _DRUM_PAN["snare"], _SINE, attack=0.001, tau=0.045, release=0.015)
    elif drum == "kick":
        _kick(left, right, rate, start, 0.50 * vel)
    elif drum == "crash":
        _burst(left, right, rate, start, 0.30 * vel, _DRUM_PAN["crash"],
               tau=0.60, dur=1.45, bright=True, offset=0.75)


# --------------------------------------------------------------------------
# The session: schedule every chair onto the mix
# --------------------------------------------------------------------------


def _mix(song: Song, head: Head | None, rhythm: Rhythm | None,
         comp: Comp | None, tempo_bpm: int, rate: int,
         dynamics: Dynamics | None = None
         ) -> tuple[list[float], list[float]]:
    spb = 60.0 / tempo_bpm            # seconds per beat
    bar_s = 4.0 * spb
    lvl = (lambda _bar: 1.0) if dynamics is None else dynamics.level

    def t(eighth: int) -> float:
        """A swung global eighth-grid point, in seconds (as midi.swung_tick)."""
        beat, off = divmod(eighth, 2)
        return (beat + (_SWING if off else 0.0)) * spb

    frames = int((len(song.chords) * bar_s + TAIL_SECONDS) * rate)
    left = [0.0] * frames
    right = [0.0] * frames

    # The piano: whole-note pads, or real comping when handed a Comp.
    if comp is None:
        for i, voicing in enumerate(song.voicings):
            for m in voicing:
                _tone(left, right, rate, i * bar_s, bar_s, _hz(m),
                      _PIANO_AMP * lvl(i), _PIANO_PAN, _PIANO,
                      _PIANO_ATTACK, _PIANO_TAU, _PIANO_RELEASE)
    else:
        for i, hit in comp.hits():
            grid = i * EIGHTHS_PER_BAR + hit.eighth
            start, end = t(grid), t(grid + hit.duration)
            amp = _PIANO_AMP * lvl(i) * (_ACCENT if hit.accent else 1.0)
            for m in song.voicings[hit.chord]:
                _tone(left, right, rate, start, end - start, _hz(m),
                      amp, _PIANO_PAN, _PIANO,
                      _PIANO_ATTACK, _PIANO_TAU, _PIANO_RELEASE)

    # The singer: swung eighths, an accent on every bar's entrance, vibrato.
    if head is not None:
        eighth = 0
        for bar_index, bar in enumerate(head.bars):
            entered = False
            for note in bar:
                if not note.is_rest:
                    amp = (_VOICE_AMP * lvl(bar_index)
                           * (1.0 if entered else _ACCENT))
                    entered = True
                    start, end = t(eighth), t(eighth + note.duration)
                    _tone(left, right, rate, start, end - start,
                          _hz(note.midi), amp, _VOICE_PAN, _VOICE,
                          _VOICE_ATTACK, _VOICE_TAU, _VOICE_RELEASE,
                          vibrato=True)
                eighth += note.duration

    if rhythm is not None:
        # The bass: straight quarters (even grid points swing nowhere).
        eighth = 0
        for bar_index, bar in enumerate(rhythm.bass):
            on_downbeat = True
            for note in bar:
                amp = (_BASS_AMP * lvl(bar_index)
                       * (1.15 if on_downbeat else 1.0))
                on_downbeat = False
                start, end = t(eighth), t(eighth + note.duration)
                _tone(left, right, rate, start, end - start, _hz(note.midi),
                      amp, _BASS_PAN, _BASS,
                      _BASS_ATTACK, _BASS_TAU, _BASS_RELEASE)
                eighth += note.duration

        # The drums: swung hits, shaped noise.
        for i, bar in enumerate(rhythm.drums):
            for hit in bar:
                _drum(left, right, rate,
                      t(i * EIGHTHS_PER_BAR + hit.eighth), hit.drum,
                      hit.velocity * lvl(i))

    return left, right


# --------------------------------------------------------------------------
# The bounce: normalize, interleave, wrap in RIFF
# --------------------------------------------------------------------------


def render(song: Song, head: Head | None = None,
           rhythm: Rhythm | None = None,
           comp: Comp | None = None,
           tempo_bpm: int = DEFAULT_TEMPO,
           sample_rate: int = SAMPLE_RATE,
           dynamics: Dynamics | None = None) -> bytes:
    """Render the song (with optional head, rhythm section, and comping)
    as a 16-bit stereo PCM WAV. The mix is normalized to PEAK, so the
    band can never clip, and the same inputs give the same bytes.
    A Dynamics shapes every chair's level bar by bar — the mix is still
    normalized, so what survives is the *arc*, exactly as it should be."""
    if dynamics is not None and len(dynamics.levels) != len(song.chords):
        raise ValueError(
            f"dynamics has {len(dynamics.levels)} levels "
            f"for {len(song.chords)} bars")
    left, right = _mix(song, head, rhythm, comp, tempo_bpm, sample_rate,
                       dynamics)

    peak = max(max(abs(v) for v in left), max(abs(v) for v in right), 1e-12)
    scale = PEAK * 32767.0 / peak

    pcm = array("h", bytes(4 * len(left)))
    j = 0
    for k in range(len(left)):
        pcm[j] = int(left[k] * scale)
        pcm[j + 1] = int(right[k] * scale)
        j += 2
    if sys.byteorder == "big":  # pragma: no cover - WAV data is little-endian
        pcm.byteswap()
    data = pcm.tobytes()

    block_align = CHANNELS * BITS // 8
    fmt = struct.pack("<HHIIHH", 1, CHANNELS, sample_rate,
                      sample_rate * block_align, block_align, BITS)
    body = (b"WAVE"
            + b"fmt " + struct.pack("<I", len(fmt)) + fmt
            + b"data" + struct.pack("<I", len(data)) + data)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def default_filename(song: Song) -> str:
    """A recallable filename: slugged title plus the seed."""
    slug = "-".join(song.title.lower().split())
    return f"{slug}-{song.seed}.wav"


def write(path: str, song: Song, head: Head | None = None,
          rhythm: Rhythm | None = None,
          comp: Comp | None = None,
          tempo_bpm: int = DEFAULT_TEMPO,
          sample_rate: int = SAMPLE_RATE,
          dynamics: Dynamics | None = None) -> str:
    """Write the rendered song to `path` and return the path."""
    with open(path, "wb") as f:
        f.write(render(song, head, rhythm, comp, tempo_bpm, sample_rate,
                       dynamics))
    return path
