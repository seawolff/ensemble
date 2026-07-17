"""The arrangement's guarantees: a real road map, honestly played.

An arrangement must be deterministic, its sections must tile the
performance exactly, the singer must sit out the intro and sing the
same head over the form, the tag must take the real cadence around,
and the whole thing must be spelled in the same four objects the
renderers already read — so both renderers accept it unchanged.
"""

import json
import struct

import pytest

from changes import audio, midi
from changes.__main__ import main
from changes.arrange import (
    INTRO_BARS,
    INTRO_STYLES,
    TEMPO_POCKETS,
    arrange,
)
from changes.comp import comp
from changes.head import EIGHTHS_PER_BAR, sing
from changes.progression import compose
from changes.rhythm import swing
from changes.theory import diatonic_chord
from changes.voicing import HIGH, LOW


@pytest.fixture
def song():
    return compose("Bb", bars=16, seed=1959)


@pytest.fixture
def head(song):
    return sing(song)


@pytest.fixture
def perf(song, head):
    return arrange(song, head)


def _section(perf, name):
    return next(s for s in perf.sections if s.name == name)


# ---------------------------------------------------------------------------
# Determinism and shape
# ---------------------------------------------------------------------------

def test_arrange_is_deterministic(song, head):
    assert arrange(song, head) == arrange(song, head)


def test_sections_tile_the_performance_exactly(perf):
    assert [s.name for s in perf.sections] == ["intro", "head", "tag"]
    position = 0
    for section in perf.sections:
        assert section.start == position
        assert section.length > 0
        position = section.stop
    assert position == len(perf.song.chords)
    assert len(perf.head.bars) == len(perf.song.chords)


def test_every_part_covers_every_bar(perf):
    bars = len(perf.song.chords)
    assert len(perf.song.voicings) == bars
    assert len(perf.rhythm.bass) == bars
    assert len(perf.rhythm.drums) == bars
    assert len(perf.comp.bars) == bars


def test_performance_voicings_are_four_voices_in_register(perf):
    for voicing in perf.song.voicings:
        assert len(voicing) == 4
        assert all(LOW <= n <= HIGH for n in voicing)


# ---------------------------------------------------------------------------
# The intro
# ---------------------------------------------------------------------------

def test_intro_is_four_bars_the_singer_sits_out(perf):
    intro = _section(perf, "intro")
    assert intro.length == INTRO_BARS
    for bar in perf.head.bars[intro.start:intro.stop]:
        assert all(note.is_rest for note in bar)
        assert sum(note.duration for note in bar) == EIGHTHS_PER_BAR


def test_intro_is_a_classic_call(song, perf):
    intro = perf.song.chords[:INTRO_BARS]
    assert perf.intro_style in INTRO_STYLES
    if perf.intro_style == "turnaround":
        expected = tuple(diatonic_chord(song.key, d) for d in (1, 6, 2, 5))
    else:
        expected = song.chords[-INTRO_BARS:]
    assert intro == expected


def test_singer_enters_at_the_top_of_the_head(perf):
    head_section = _section(perf, "head")
    first_bar = perf.head.bars[head_section.start]
    assert any(not note.is_rest for note in first_bar)


# ---------------------------------------------------------------------------
# The head and the tag
# ---------------------------------------------------------------------------

def test_head_section_is_the_form_minus_its_final_bar(song, head, perf):
    section = _section(perf, "head")
    assert section.length == len(song.chords) - 1
    assert perf.song.chords[section.start:section.stop] == song.chords[:-1]
    assert perf.head.bars[section.start:section.stop] == head.bars[:-1]


def test_tag_takes_the_real_cadence_around_then_lands(song, head, perf):
    tag = _section(perf, "tag")
    chords = perf.song.chords[tag.start:tag.stop]
    bars = perf.head.bars[tag.start:tag.stop]

    cycles = (tag.length - 1) // 2
    assert cycles in (1, 2)
    assert tag.length == 2 * cycles + 1
    assert chords == (song.chords[-3], song.chords[-2]) * cycles + (song.chords[-1],)
    assert bars == (head.bars[-3], head.bars[-2]) * cycles + (head.bars[-1],)


def test_the_last_chord_lands_exactly_once_at_the_end(song, perf):
    # The form's resolution is deferred to the final bar of the night.
    assert perf.song.chords[-1] == song.chords[-1]
    assert perf.head.bars[-1] == sing(song).bars[-1]


# ---------------------------------------------------------------------------
# The tempo pocket
# ---------------------------------------------------------------------------

def test_tempo_sits_in_a_named_pocket(perf):
    assert (perf.tempo_bpm, perf.feel) in TEMPO_POCKETS


def test_different_seeds_call_different_nights():
    tempos, styles, cycle_counts = set(), set(), set()
    for seed in range(40):
        song = compose("F", bars=8, seed=seed)
        perf = arrange(song, sing(song))
        tempos.add(perf.tempo_bpm)
        styles.add(perf.intro_style)
        cycle_counts.add((_section(perf, "tag").length - 1) // 2)
    assert len(tempos) >= 2
    assert styles == set(INTRO_STYLES)
    assert cycle_counts == {1, 2}


# ---------------------------------------------------------------------------
# The band reads the whole road map
# ---------------------------------------------------------------------------

def test_rhythm_and_comp_are_derived_from_the_performance(perf):
    assert perf.rhythm == swing(perf.song)
    assert perf.comp == comp(perf.song)


def test_tiny_forms_still_get_a_full_night():
    song = compose("C", bars=4, seed=7)
    perf = arrange(song, sing(song))
    assert [s.name for s in perf.sections] == ["intro", "head", "tag"]
    assert perf.sections[-1].stop == len(perf.song.chords)


# ---------------------------------------------------------------------------
# The renderers accept a performance unchanged
# ---------------------------------------------------------------------------

def test_midi_renders_the_performance(perf):
    data = midi.render(perf.song, perf.head, perf.rhythm, perf.comp,
                       tempo_bpm=perf.tempo_bpm)
    assert data[:4] == b"MThd"
    assert int.from_bytes(data[10:12], "big") == 5  # conductor + 4 chairs
    assert data.count(b"MTrk") == 5


def test_audio_renders_the_performance_to_the_exact_length():
    song = compose("C", bars=4, seed=7)
    perf = arrange(song, sing(song))
    rate = 8000
    wav = audio.render(perf.song, perf.head, perf.rhythm, perf.comp,
                       tempo_bpm=perf.tempo_bpm, sample_rate=rate)
    assert wav[:4] == b"RIFF" and wav[8:12] == b"WAVE"
    (data_size,) = struct.unpack("<I", wav[40:44])
    bar_seconds = 4.0 * 60.0 / perf.tempo_bpm
    expected_frames = int((len(perf.song.chords) * bar_seconds
                           + audio.TAIL_SECONDS) * rate)
    assert data_size == expected_frames * 4  # 16-bit stereo


# ---------------------------------------------------------------------------
# The seam and the CLI
# ---------------------------------------------------------------------------

def test_to_dict_carries_the_plan_and_every_part(perf):
    data = perf.to_dict()
    assert set(data) == {"tempo_bpm", "feel", "intro_style", "sections",
                         "song", "head", "rhythm", "comp"}
    assert [s["name"] for s in data["sections"]] == ["intro", "head", "tag"]
    assert len(data["song"]["bars"]) == len(perf.song.chords)


def test_cli_arrange_prints_the_road_map(capsys):
    assert main(["Bb", "16", "1959", "--arrange"]) == 0
    out = capsys.readouterr().out
    assert "bpm" in out
    assert "intro" in out and "head" in out and "tag" in out


def test_cli_arrange_json_is_the_performance(capsys):
    assert main(["Bb", "16", "1959", "--arrange", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["tempo_bpm"] == data["tempo_bpm"]  # parses at all
    assert {"sections", "song", "head", "rhythm", "comp"} <= set(data)
    total = sum(s["length"] for s in data["sections"])
    assert total == len(data["song"]["bars"])
