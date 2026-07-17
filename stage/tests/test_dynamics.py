"""Breath: the dynamic arc, and proof the renderers honor it.

The MIDI checks scan the note-on bytes with an independent mini-reader
(as test_midi does), so we verify what a real player will hear — not
our own scaling code.
"""

import json

import pytest

from changes import audio, midi
from changes.__main__ import main
from changes.arrange import arrange
from changes.comp import comp
from changes.dynamics import CEIL, FLOOR, LANDING, Dynamics, marking, shape
from changes.head import sing
from changes.progression import compose
from changes.rhythm import swing

SEEDS = (7, 59, 414, 1959)


@pytest.fixture(scope="module")
def song():
    return compose("Bb", bars=16, seed=1959)


@pytest.fixture(scope="module")
def head(song):
    return sing(song)


@pytest.fixture(scope="module")
def band(song, head):
    return head, swing(song), comp(song)


@pytest.fixture(scope="module")
def dyn(song):
    return shape(song)


# ---------------------------------------------------------------------------
# The arc itself
# ---------------------------------------------------------------------------

def test_same_song_same_arc(song, dyn):
    again = compose("Bb", bars=16, seed=1959)
    assert shape(again).levels == dyn.levels


def test_one_level_per_bar(song, dyn):
    assert len(dyn.levels) == len(song.chords)


def test_every_bar_lives_inside_the_rails():
    for seed in SEEDS:
        arc = shape(compose("F", bars=16, seed=seed))
        assert all(FLOOR <= v <= CEIL for v in arc.levels[:-1])
        assert arc.levels[-1] == LANDING


def test_the_landing_is_the_strongest_bar_of_the_night():
    for seed in SEEDS:
        arc = shape(compose("Eb", bars=16, seed=seed))
        assert max(arc.levels) == arc.levels[-1]
        assert all(v < arc.levels[-1] for v in arc.levels[:-1])


def test_the_form_builds():
    """The last quarter of the form plays stronger than the first."""
    for seed in SEEDS:
        levels = shape(compose("C", bars=16, seed=seed)).levels
        n = len(levels)
        opening = levels[:n // 4]
        closing = levels[3 * n // 4:-1]  # the landing would be cheating
        assert sum(opening) / len(opening) < sum(closing) / len(closing)


def test_arranged_the_intro_settles_and_the_tag_hushes():
    """With sections: intro under the head, and the top of the tag is
    the quietest bar of the whole night — the oldest ending there is."""
    for seed in SEEDS:
        song = compose("Bb", bars=16, seed=seed)
        perf = arrange(song, sing(song))
        arc = shape(perf.song, perf.sections)
        assert len(arc.levels) == len(perf.song.chords)

        by_name = {s.name: s for s in perf.sections}
        intro, head_s, tag = by_name["intro"], by_name["head"], by_name["tag"]
        intro_levels = arc.levels[intro.start:intro.stop]
        head_levels = arc.levels[head_s.start:head_s.stop]

        mean = lambda xs: sum(xs) / len(xs)  # noqa: E731
        assert mean(intro_levels) < mean(head_levels)
        assert arc.levels[tag.start] == min(arc.levels)  # the hush
        assert arc.levels[-1] == LANDING                 # the landing


def test_markings_read_like_a_copyist_wrote_them(dyn):
    assert marking(0.58) == "p"
    assert marking(0.72) == "mp"
    assert marking(0.85) == "mf"
    assert marking(1.0) == "f"
    assert marking(LANDING) == "ff"
    assert len(dyn.marks()) == len(dyn.levels)
    assert dyn.marks()[-1] == "ff"
    assert dyn.marks().count("ff") == 1  # only the landing reads ff


def test_arc_line_groups_bars_like_the_chart(dyn):
    line = dyn.arc(bars_per_line=4)
    assert line.count("|") == 3  # 16 bars, four systems
    assert line.split(" | ")[0].count(" ") == 3


def test_to_dict_is_plain_json(dyn):
    data = json.loads(json.dumps(dyn.to_dict()))
    assert set(data) == {"levels", "marks"}
    assert len(data["levels"]) == len(data["marks"]) == len(dyn.levels)


# ---------------------------------------------------------------------------
# MIDI honors the arc (independent byte scan)
# ---------------------------------------------------------------------------

def _read_var_len(data, i):
    value = 0
    while True:
        value = (value << 7) | (data[i] & 0x7F)
        i += 1
        if not data[i - 1] & 0x80:
            return value, i


def _track_bodies(smf):
    bodies, i = [], 14  # skip MThd
    while i < len(smf):
        length = int.from_bytes(smf[i + 4:i + 8], "big")
        bodies.append(smf[i + 8:i + 8 + length])
        i += 8 + length
    return bodies


def _note_ons(body):
    """Every (tick, note, velocity) from one track, independently read."""
    out, tick, i = [], 0, 0
    while i < len(body):
        delta, i = _read_var_len(body, i)
        tick += delta
        status = body[i]
        if status == 0xFF:
            length, j = _read_var_len(body, i + 2)
            i = j + length
        elif status & 0xF0 in (0x90, 0x80):
            if status & 0xF0 == 0x90:
                out.append((tick, body[i + 1], body[i + 2]))
            i += 3
        elif status & 0xF0 == 0xC0:
            i += 2
        else:  # pragma: no cover
            raise AssertionError(f"unexpected status byte {status:#x}")
    return out


def test_flat_dynamics_leave_the_midi_byte_identical(song, band):
    head, rhythm, comping = band
    plain = midi.render(song, head, rhythm, comping)
    ones = Dynamics(levels=(1.0,) * len(song.chords))
    assert midi.render(song, head, rhythm, comping, dynamics=ones) == plain


def test_the_crescendo_is_in_the_bytes(song, band, dyn):
    head, rhythm, comping = band
    smf = midi.render(song, head, rhythm, comping, dynamics=dyn)
    assert smf != midi.render(song, head, rhythm, comping)

    voice = _note_ons(_track_bodies(smf)[2])
    assert voice[0][2] < voice[-1][2]  # the singer lands louder than she opened
    for _tick, _note, velocity in voice:
        assert 1 <= velocity <= 127


def test_every_chair_lands_the_final_bar_strongest(song, band, dyn):
    head, rhythm, comping = band
    smf = midi.render(song, head, rhythm, comping, dynamics=dyn)
    final_tick = (len(song.chords) - 1) * midi.BAR_TICKS
    for body in _track_bodies(smf)[1:]:
        ons = _note_ons(body)
        first = [v for t, _n, v in ons if t < midi.BAR_TICKS]
        final = [v for t, _n, v in ons if t >= final_tick]
        assert final and first
        assert max(final) > max(first)


def test_extreme_levels_stay_legal(song, band):
    head, rhythm, comping = band
    wild = Dynamics(levels=(0.001,) * 15 + (5.0,))
    smf = midi.render(song, head, rhythm, comping, dynamics=wild)
    for body in _track_bodies(smf)[1:]:
        for _tick, _note, velocity in _note_ons(body):
            assert 1 <= velocity <= 127


def test_midi_rejects_an_arc_of_the_wrong_length(song, band):
    head, rhythm, comping = band
    with pytest.raises(ValueError):
        midi.render(song, head, rhythm, comping,
                    dynamics=Dynamics(levels=(1.0, 1.0)))


# ---------------------------------------------------------------------------
# The WAV honors the arc
# ---------------------------------------------------------------------------

def test_shaped_wav_changes_the_record_but_not_its_length(song, band, dyn):
    head, rhythm, comping = band
    plain = audio.render(song, head, rhythm, comping, sample_rate=8000)
    shaped = audio.render(song, head, rhythm, comping, sample_rate=8000,
                          dynamics=dyn)
    assert shaped != plain
    assert len(shaped) == len(plain)


def test_wav_rejects_an_arc_of_the_wrong_length(song, band):
    head, rhythm, comping = band
    with pytest.raises(ValueError):
        audio.render(song, head, rhythm, comping, sample_rate=8000,
                     dynamics=Dynamics(levels=(1.0,)))


# ---------------------------------------------------------------------------
# The CLI plays with dynamics by default
# ---------------------------------------------------------------------------

def test_cli_prints_the_arc_on_the_bandstand_line(capsys):
    assert main(["Bb", "16", "1959"]) == 0
    out = capsys.readouterr().out
    assert "dyn: " in out
    assert "ff" in out  # the landing


def test_cli_json_carries_the_dynamics(capsys):
    assert main(["Bb", "16", "1959", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data["dynamics"]["levels"]) == len(data["bars"])
    assert data["dynamics"]["marks"][-1] == "ff"


def test_cli_arranged_json_shapes_the_whole_performance(capsys):
    assert main(["Bb", "16", "1959", "--arrange", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    total = sum(s["length"] for s in data["sections"])
    assert len(data["dynamics"]["levels"]) == total


def test_cli_flat_turns_the_arc_off(capsys):
    assert main(["Bb", "16", "1959", "--flat", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert "dynamics" not in data
