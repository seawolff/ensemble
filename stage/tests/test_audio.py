"""Air: WAV synthesis invariants.

These tests include a minimal independent RIFF/WAV parser, so we're
checking the bytes a real audio player will hear — not our own writing
code. Renders use a low sample rate to keep the suite quick; the format
math is rate-independent.
"""

import math
import struct

import pytest

from changes import __main__ as cli
from changes.audio import (
    PEAK,
    TAIL_SECONDS,
    default_filename,
    render,
    write,
)
from changes.comp import comp
from changes.head import sing
from changes.progression import Song, compose
from changes.rhythm import swing
from changes.theory import Chord

RATE = 8000  # fast test renders; SAMPLE_RATE stays the CLI default
TEMPO = 144


# ---------------------------------------------------------------------------
# A tiny independent WAV reader
# ---------------------------------------------------------------------------

def _parse(wav: bytes):
    """Return (fmt fields, list of (left, right) int frames)."""
    assert wav[:4] == b"RIFF"
    assert struct.unpack("<I", wav[4:8])[0] == len(wav) - 8
    assert wav[8:12] == b"WAVE"

    chunks = {}
    i = 12
    while i < len(wav):
        tag = wav[i:i + 4]
        size = struct.unpack("<I", wav[i + 4:i + 8])[0]
        chunks[tag] = wav[i + 8:i + 8 + size]
        i += 8 + size + (size & 1)

    fmt = struct.unpack("<HHIIHH", chunks[b"fmt "][:16])
    data = chunks[b"data"]
    samples = struct.unpack(f"<{len(data) // 2}h", data)
    frames = list(zip(samples[0::2], samples[1::2]))
    return fmt, frames


def _rms(values) -> float:
    return math.sqrt(sum(v * v for v in values) / max(1, len(values)))


# ---------------------------------------------------------------------------
# Fixtures: one band, rendered once
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def song():
    return compose("F", bars=8, seed=414)


@pytest.fixture(scope="module")
def band(song):
    return sing(song), swing(song), comp(song)


@pytest.fixture(scope="module")
def wav(song, band):
    head, rhythm, comping = band
    return render(song, head, rhythm, comping, sample_rate=RATE)


@pytest.fixture(scope="module")
def parsed(wav):
    return _parse(wav)


# ---------------------------------------------------------------------------
# File shape
# ---------------------------------------------------------------------------

def test_header_declares_16_bit_stereo_pcm(parsed):
    (audio_format, channels, rate, byte_rate, block_align, bits), _ = parsed
    assert audio_format == 1  # uncompressed PCM
    assert channels == 2
    assert rate == RATE
    assert bits == 16
    assert block_align == 4
    assert byte_rate == RATE * 4


def test_duration_is_the_form_plus_the_tail(song, parsed):
    _, frames = parsed
    beats = len(song.chords) * 4
    expected = int((beats * 60.0 / TEMPO + TAIL_SECONDS) * RATE)
    assert len(frames) == expected


def test_render_is_deterministic(song, band, wav):
    head, rhythm, comping = band
    assert render(song, head, rhythm, comping, sample_rate=RATE) == wav


# ---------------------------------------------------------------------------
# The mix
# ---------------------------------------------------------------------------

def test_the_band_is_audible(parsed):
    _, frames = parsed
    assert _rms([l for l, _ in frames]) > 500
    assert _rms([r for _, r in frames]) > 500


def test_normalized_to_peak_and_never_clipping(parsed):
    _, frames = parsed
    loudest = max(max(abs(l), abs(r)) for l, r in frames)
    target = PEAK * 32767
    assert target - 2 <= loudest <= target  # normalized, headroom intact
    assert loudest < 32767                  # and physically unclipped


def test_stereo_image_puts_piano_and_drums_apart(parsed):
    _, frames = parsed
    assert any(l != r for l, r in frames)


def test_every_chair_changes_the_sound(song, band):
    head, rhythm, comping = band
    takes = {
        render(song, sample_rate=RATE),
        render(song, head, sample_rate=RATE),
        render(song, head, rhythm, sample_rate=RATE),
        render(song, head, rhythm, comping, sample_rate=RATE),
    }
    assert len(takes) == 4  # each player added is a different record


def test_piano_alone_still_makes_sound(song):
    _, frames = _parse(render(song, sample_rate=RATE))
    assert _rms([l for l, _ in frames]) > 500


def test_the_ring_fades_into_the_tail(parsed):
    _, frames = parsed
    window = int(0.02 * RATE)
    last = [l for l, _ in frames[-window:]]
    everything = [l for l, _ in frames]
    assert _rms(last) < 0.3 * _rms(everything)


# ---------------------------------------------------------------------------
# Pitch: the synth plays the note it was asked for
# ---------------------------------------------------------------------------

def test_a_lone_middle_c_sounds_at_middle_c():
    one_bar = Song(title="Test Tone", key=0, seed=1,
                   chords=(Chord(0, "maj7"),), voicings=((60,),))
    _, frames = _parse(render(one_bar, sample_rate=RATE))
    # Autocorrelate the sustained part of the pad (skip the attack).
    start = int(0.2 * RATE)
    chunk = [l for l, _ in frames[start:start + int(0.5 * RATE)]]
    lags = range(int(RATE / 600), int(RATE / 100))
    n = len(chunk) - max(lags)
    scores = {lag: sum(chunk[i] * chunk[i + lag] for i in range(0, n, 4))
              for lag in lags}
    top = max(scores.values())
    # A periodic wave correlates at every multiple of its period; the
    # fundamental is the *shortest* lag that is nearly as good as the best.
    best = min(lag for lag, s in scores.items() if s >= 0.9 * top)
    heard = RATE / best
    expected = 440.0 * 2 ** ((60 - 69) / 12)  # middle C, 261.63 Hz
    assert abs(heard - expected) / expected < 0.05


# ---------------------------------------------------------------------------
# Files and the CLI
# ---------------------------------------------------------------------------

def test_default_filename_slugs_title_and_seed(song):
    name = default_filename(song)
    assert name == f"{'-'.join(song.title.lower().split())}-414.wav"


def test_write_puts_the_render_on_disk(tmp_path, song, band, wav):
    head, rhythm, comping = band
    path = tmp_path / "take.wav"
    assert write(str(path), song, head, rhythm, comping,
                 sample_rate=RATE) == str(path)
    assert path.read_bytes() == wav


def test_cli_wav_flag_records_the_band(tmp_path, capsys):
    path = tmp_path / "gig.wav"
    assert cli.main(["F", "8", "414", f"--wav={path}"]) == 0
    capsys.readouterr()
    fmt, frames = _parse(path.read_bytes())
    assert fmt[2] == 22050  # the CLI records at full rate
    assert _rms([l for l, _ in frames]) > 500
