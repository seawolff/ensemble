"""The comping hand: guarantees that the piano plays time, not pads.

Data-level invariants on `comp(song)` (grid discipline, honest pushes,
no tangled hands, a held final chord), then MIDI invariants: with a
Comp the piano track plays exactly the comp hits on the swung grid,
and without one the render is byte-identical to what Duke and Ella
already shipped.
"""

import pytest

from test_midi import _chunks, _decode_track, _notes

from changes.comp import EIGHTHS_PER_BAR, Comp, CompHit, comp
from changes.midi import render, swung_tick
from changes.progression import compose

SEEDS = (7, 42, 1959, 2026, 90210, 424242, 8675309, 31337)


@pytest.fixture(scope="module")
def songs():
    return [compose("Bb", bars=16, seed=s) for s in SEEDS]


@pytest.fixture(scope="module")
def song():
    return compose("Bb", bars=16, seed=1959)


# ---------------------------------------------------------------------------
# Shape and determinism
# ---------------------------------------------------------------------------

def test_same_song_same_comping(song):
    again = compose("Bb", bars=16, seed=1959)
    assert comp(song) == comp(again)


def test_different_seeds_comp_differently(songs):
    charts = {comp(s).bars for s in songs}
    assert len(charts) > 1


def test_one_bar_of_comping_per_bar_of_form(songs):
    for s in songs:
        assert len(comp(s).bars) == len(s.chords)


def test_every_hit_sits_on_the_grid(songs):
    for s in songs:
        for _i, hit in comp(s).hits():
            assert 0 <= hit.eighth < EIGHTHS_PER_BAR
            assert hit.duration >= 1


# ---------------------------------------------------------------------------
# Honest pushes
# ---------------------------------------------------------------------------

def test_hits_play_their_own_chord_unless_pushing(songs):
    """A hit's chord is its bar's own — or the next bar's, only as a
    push from the and-of-four that actually crosses the barline."""
    for s in songs:
        for i, hit in comp(s).hits():
            if hit.chord == i:
                assert hit.eighth + hit.duration <= EIGHTHS_PER_BAR
            else:
                assert hit.chord == i + 1
                assert hit.eighth == EIGHTHS_PER_BAR - 1
                assert hit.is_push


def test_pushes_never_target_the_final_bar(songs):
    for s in songs:
        final = len(s.chords) - 1
        for _i, hit in comp(s).hits():
            assert not (hit.is_push and hit.chord == final)


def test_the_hands_never_tangle(songs):
    """Strikes never overlap: each hit releases before (or exactly as)
    the next one lands, pushes included."""
    for s in songs:
        spans = sorted(
            (i * EIGHTHS_PER_BAR + h.eighth,
             i * EIGHTHS_PER_BAR + h.eighth + h.duration)
            for i, h in comp(s).hits()
        )
        for (_on, off), (next_on, _next_off) in zip(spans, spans[1:]):
            assert off <= next_on


def test_every_chord_gets_played(songs):
    for s in songs:
        sounded = {hit.chord for _i, hit in comp(s).hits()}
        assert sounded == set(range(len(s.chords)))


def test_the_comping_syncopates_somewhere(songs):
    """Across a handful of tunes, the piano hits swung 'ands' — and
    every off-beat strike is accented."""
    off_beat_hits = 0
    for s in songs:
        for _i, hit in comp(s).hits():
            if hit.eighth % 2 == 1:
                off_beat_hits += 1
                assert hit.accent
    assert off_beat_hits > 0


def test_final_bar_is_one_whole_note_home(songs):
    for s in songs:
        final = len(s.chords) - 1
        (last,) = comp(s).bars[final]
        assert last == CompHit(0, EIGHTHS_PER_BAR, final, True)


# ---------------------------------------------------------------------------
# The seam
# ---------------------------------------------------------------------------

def test_to_dict_round_trips_the_hits(song):
    comping = comp(song)
    data = comping.to_dict()
    assert data["eighths_per_bar"] == EIGHTHS_PER_BAR
    rebuilt = Comp(bars=tuple(
        tuple(CompHit(h["eighth"], h["duration"], h["chord"], h["accent"])
              for h in bar)
        for bar in data["bars"]
    ))
    assert rebuilt == comping


# ---------------------------------------------------------------------------
# MIDI: the piano finally comps (decoded independently, see test_midi)
# ---------------------------------------------------------------------------

def _piano_notes(song, comping):
    chunks = _chunks(render(song, comp=comping))
    return _notes(_decode_track(chunks[2][1]))  # MThd, conductor, piano


def test_without_a_comp_the_render_is_untouched(song):
    """Duke's and Ella's tracks stay byte-identical when nobody comps."""
    assert render(song) == render(song, comp=None)
    chunks_flat = _chunks(render(song))
    chunks_comped = _chunks(render(song, comp=comp(song)))
    assert chunks_flat[0] == chunks_comped[0]  # same header shape
    assert chunks_flat[1] == chunks_comped[1]  # same conductor
    assert chunks_flat[2] != chunks_comped[2]  # the piano moved


def test_piano_plays_exactly_the_comp_hits(song):
    comping = comp(song)
    expected = []
    for i, hit in comping.hits():
        grid = i * EIGHTHS_PER_BAR + hit.eighth
        for midi in song.voicings[hit.chord]:
            expected.append((swung_tick(grid),
                             swung_tick(grid + hit.duration), midi))
    got = [(on, off, m) for on, off, m, _v in _piano_notes(song, comping)]
    assert got == sorted(expected)


def test_pushed_strikes_sound_the_next_voicing_early(songs):
    """Every push lands before its barline and holds past it, playing
    the next bar's voicing."""
    pushes_heard = 0
    for s in songs:
        comping = comp(s)
        notes = _piano_notes(s, comping)
        for i, hit in comping.hits():
            if not hit.is_push:
                continue
            pushes_heard += 1
            barline = swung_tick((i + 1) * EIGHTHS_PER_BAR)
            on = swung_tick(i * EIGHTHS_PER_BAR + hit.eighth)
            struck = sorted(m for t_on, t_off, m, _v in notes
                            if t_on == on and t_off > barline)
            assert struck == list(s.voicings[hit.chord])
    assert pushes_heard > 0


def test_syncopated_hits_are_accented_in_the_midi(song):
    comping = comp(song)
    accented_ticks = {
        swung_tick(i * EIGHTHS_PER_BAR + h.eighth)
        for i, h in comping.hits() if h.accent
    }
    for on, _off, _m, vel in _piano_notes(song, comping):
        assert (vel > 72) == (on in accented_ticks)
