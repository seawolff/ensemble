"""The record button: SMF rendering invariants.

These tests include a minimal independent SMF reader, so we're checking
the bytes a real MIDI player will see — not our own writing code.
"""

import pytest

from changes.head import sing
from changes.midi import (
    BAR_TICKS,
    PPQ,
    default_filename,
    render,
    swung_tick,
    write,
)
from changes.progression import compose


# ---------------------------------------------------------------------------
# A tiny SMF decoder (no running status: the writer always emits status bytes)
# ---------------------------------------------------------------------------

def _read_var_len(data, i):
    value = 0
    while True:
        value = (value << 7) | (data[i] & 0x7F)
        i += 1
        if not data[i - 1] & 0x80:
            return value, i


def _chunks(data):
    out, i = [], 0
    while i < len(data):
        tag = data[i:i + 4]
        length = int.from_bytes(data[i + 4:i + 8], "big")
        out.append((tag, data[i + 8:i + 8 + length]))
        i += 8 + length
    return out


def _decode_track(body):
    """Yield (tick, kind, payload): kind in {'on','off','meta','program'}."""
    events, tick, i = [], 0, 0
    while i < len(body):
        delta, i = _read_var_len(body, i)
        tick += delta
        status = body[i]
        if status == 0xFF:
            kind_byte = body[i + 1]
            length, j = _read_var_len(body, i + 2)
            events.append((tick, "meta", (kind_byte, body[j:j + length])))
            i = j + length
        elif status & 0xF0 == 0x90:
            events.append((tick, "on", (status & 0x0F, body[i + 1], body[i + 2])))
            i += 3
        elif status & 0xF0 == 0x80:
            events.append((tick, "off", (status & 0x0F, body[i + 1], body[i + 2])))
            i += 3
        elif status & 0xF0 == 0xC0:
            events.append((tick, "program", (status & 0x0F, body[i + 1])))
            i += 2
        else:  # pragma: no cover - the writer never emits anything else
            raise AssertionError(f"unexpected status byte {status:#x}")
    return events


def _parsed(song, head):
    chunks = _chunks(render(song, head))
    return chunks[0], [_decode_track(body) for _tag, body in chunks[1:]]


@pytest.fixture(scope="module")
def song():
    return compose("Bb", bars=16, seed=1959)


@pytest.fixture(scope="module")
def head(song):
    return sing(song)


# ---------------------------------------------------------------------------
# File shape
# ---------------------------------------------------------------------------

def test_header_declares_format_1_three_tracks_and_ppq(song, head):
    (tag, body), tracks = _parsed(song, head)
    assert tag == b"MThd"
    assert int.from_bytes(body[0:2], "big") == 1
    assert int.from_bytes(body[2:4], "big") == 3 == len(tracks)
    assert int.from_bytes(body[4:6], "big") == PPQ


def test_without_a_head_only_conductor_and_piano(song):
    chunks = _chunks(render(song))
    assert len(chunks) == 3  # MThd + 2 MTrk
    assert all(tag == b"MTrk" for tag, _ in chunks[1:])


def test_render_is_deterministic(song, head):
    again = compose("Bb", bars=16, seed=1959)
    assert render(song, head) == render(again, sing(again))


def test_conductor_carries_title_tempo_and_time_signature(song, head):
    _header, (conductor, _piano, _voice) = _parsed(song, head)
    metas = {kind: payload for _t, k, (kind, payload) in conductor if k == "meta"}
    assert metas[0x03] == song.title.encode()
    assert int.from_bytes(metas[0x51], "big") == round(60_000_000 / 144)
    assert metas[0x58][:2] == bytes([4, 2])  # 4/4


def test_every_track_ends_together_at_the_final_barline(song, head):
    _header, tracks = _parsed(song, head)
    end = len(song.chords) * BAR_TICKS
    for track in tracks:
        last_tick, kind, (meta_kind, _p) = track[-1]
        assert (kind, meta_kind, last_tick) == ("meta", 0x2F, end)


# ---------------------------------------------------------------------------
# The music
# ---------------------------------------------------------------------------

def _notes(track):
    """Pair note-ons with note-offs -> [(tick_on, tick_off, midi, velocity)]."""
    open_notes, notes = {}, []
    for tick, kind, data in track:
        if kind == "on":
            _ch, midi, vel = data
            assert midi not in open_notes, "note re-struck while sounding"
            open_notes[midi] = (tick, vel)
        elif kind == "off":
            _ch, midi, _vel = data
            on_tick, vel = open_notes.pop(midi)
            notes.append((on_tick, tick, midi, vel))
    assert not open_notes, "a note was never released"
    return sorted(notes)


def test_piano_plays_each_voicing_for_exactly_one_bar(song, head):
    _header, (_conductor, piano, _voice) = _parsed(song, head)
    notes = _notes(piano)
    assert len(notes) == 4 * len(song.chords)
    for i, voicing in enumerate(song.voicings):
        bar = [n for n in notes if n[0] == i * BAR_TICKS]
        assert sorted(midi for _on, _off, midi, _v in bar) == list(voicing)
        assert all(off == (i + 1) * BAR_TICKS for _on, off, _m, _v in bar)


def test_voice_sings_every_sounded_note_in_order(song, head):
    _header, (_conductor, _piano, voice) = _parsed(song, head)
    pitches = [midi for _on, _off, midi, _v in _notes(voice)]
    assert pitches == [n.midi for n in head.sounded()]


def test_voice_rhythm_is_the_swung_head_rhythm(song, head):
    _header, (_conductor, _piano, voice) = _parsed(song, head)
    expected, eighth = [], 0
    for bar in head.bars:
        for note in bar:
            if not note.is_rest:
                expected.append((swung_tick(eighth),
                                 swung_tick(eighth + note.duration)))
            eighth += note.duration
    assert [(on, off) for on, off, _m, _v in _notes(voice)] == expected


def test_bar_entrances_are_accented(song, head):
    _header, (_conductor, _piano, voice) = _parsed(song, head)
    entrance_ticks = set()
    eighth = 0
    for bar in head.bars:
        entered = False
        for note in bar:
            if not note.is_rest and not entered:
                entrance_ticks.add(swung_tick(eighth))
                entered = True
            eighth += note.duration
    for on, _off, _midi, vel in _notes(voice):
        assert (vel > 92) == (on in entrance_ticks)


# ---------------------------------------------------------------------------
# Swing and plumbing
# ---------------------------------------------------------------------------

def test_swing_delays_only_the_offbeats():
    assert [swung_tick(e) for e in range(5)] == [0, 320, 480, 800, 960]
    assert swung_tick(8) == BAR_TICKS  # bar lines don't swing


def test_write_puts_the_render_on_disk(tmp_path, song, head):
    path = tmp_path / default_filename(song)
    assert write(str(path), song, head) == str(path)
    assert path.read_bytes() == render(song, head)


def test_default_filename_is_a_recallable_slug(song):
    name = default_filename(song)
    assert name == f"{song.title.lower().replace(' ', '-')}-1959.mid"
