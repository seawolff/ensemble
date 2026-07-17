"""The rhythm section: walking-bass and drum invariants, plus the MIDI.

The bass promises: root on every downbeat, four-on-the-floor quarters,
a real approach note into every bar change, everything in an upright's
register, and a held root to end. The drums promise time: the ride
pattern every bar, hats on two and four, a feathered kick, snare only
on the off-beats, and a final crash. The MIDI promises five tracks that
end together with every note released — checked with the same
independent SMF decoder the record button's own tests use.
"""

import pytest

from test_midi import _chunks, _decode_track, _notes

from changes.midi import BAR_TICKS, PPQ, render, swung_tick
from changes.progression import compose
from changes.rhythm import (
    BASS_HIGH,
    BASS_LOW,
    DRUM_NOTES,
    EIGHTHS_PER_BAR,
    HAT_PATTERN,
    KICK_PATTERN,
    RIDE_PATTERN,
    swing,
)

_MAX_LEAP = 12  # the walk never jumps more than an octave
_APPROACH_INTERVALS = {1, 5, 7}  # chromatic, or a fourth/fifth resolution


@pytest.fixture(scope="module")
def song():
    return compose("Bb", bars=16, seed=1959)


@pytest.fixture(scope="module")
def rhythm(song):
    return swing(song)


def various_songs():
    return [
        compose(key, bars=bars, seed=seed)
        for key, bars, seed in [
            ("C", 16, 1), ("Bb", 32, 1959), ("F", 4, 7), ("Eb", 12, 424),
            ("A", 16, 90210), ("Gb", 8, 3), ("D", 24, 555), ("B", 16, 2718),
        ]
    ]


# ---------------------------------------------------------------------------
# The bass
# ---------------------------------------------------------------------------

def test_swing_is_deterministic(song, rhythm):
    assert swing(compose("Bb", bars=16, seed=1959)) == rhythm


def test_one_bass_bar_per_chord(song, rhythm):
    assert len(rhythm.bass) == len(song.chords)


@pytest.mark.parametrize("song_", various_songs(), ids=lambda s: s.title)
def test_bass_walks_quarters_and_holds_the_last_bar(song_):
    rhythm = swing(song_)
    for bar in rhythm.bass[:-1]:
        assert [n.duration for n in bar] == [2, 2, 2, 2]
    (final,) = rhythm.bass[-1]
    assert final.duration == EIGHTHS_PER_BAR


@pytest.mark.parametrize("song_", various_songs(), ids=lambda s: s.title)
def test_bass_stays_in_the_uprights_register(song_):
    for note in swing(song_).bass_line():
        assert BASS_LOW <= note.midi <= BASS_HIGH


@pytest.mark.parametrize("song_", various_songs(), ids=lambda s: s.title)
def test_every_downbeat_is_the_chords_root(song_):
    rhythm = swing(song_)
    for chord, bar in zip(song_.chords, rhythm.bass):
        assert bar[0].midi % 12 == chord.root


@pytest.mark.parametrize("song_", various_songs(), ids=lambda s: s.title)
def test_beat_four_approaches_the_next_downbeat(song_):
    rhythm = swing(song_)
    for this_bar, next_bar in zip(rhythm.bass, rhythm.bass[1:]):
        interval = abs(this_bar[-1].midi - next_bar[0].midi)
        assert interval in _APPROACH_INTERVALS


@pytest.mark.parametrize("song_", various_songs(), ids=lambda s: s.title)
def test_the_walk_never_leaps_more_than_an_octave(song_):
    line = swing(song_).bass_line()
    for a, b in zip(line, line[1:]):
        assert abs(a.midi - b.midi) <= _MAX_LEAP


def test_the_last_note_is_home(song, rhythm):
    (final,) = rhythm.bass[-1]
    assert final.midi % 12 == song.chords[-1].root


# ---------------------------------------------------------------------------
# The drums
# ---------------------------------------------------------------------------

def _positions(bar, drum):
    return [h.eighth for h in bar if h.drum == drum]


@pytest.mark.parametrize("song_", various_songs(), ids=lambda s: s.title)
def test_every_bar_but_the_last_plays_time(song_):
    rhythm = swing(song_)
    for bar in rhythm.drums[:-1]:
        assert tuple(_positions(bar, "ride")) == RIDE_PATTERN
        assert tuple(_positions(bar, "hat")) == HAT_PATTERN
        assert tuple(_positions(bar, "kick")) == KICK_PATTERN
        assert not _positions(bar, "crash")


@pytest.mark.parametrize("song_", various_songs(), ids=lambda s: s.title)
def test_snare_talks_only_on_the_off_beats(song_):
    for bar in swing(song_).drums[:-1]:
        assert all(pos % 2 == 1 for pos in _positions(bar, "snare"))


def test_the_final_bar_is_a_crash_and_a_kick(rhythm):
    assert {(h.eighth, h.drum) for h in rhythm.drums[-1]} == {
        (0, "crash"), (0, "kick"),
    }


@pytest.mark.parametrize("song_", various_songs(), ids=lambda s: s.title)
def test_all_hits_are_named_drums_at_sane_velocities(song_):
    for bar in swing(song_).drums:
        for hit in bar:
            assert hit.drum in DRUM_NOTES
            assert 0 <= hit.eighth < EIGHTHS_PER_BAR
            assert 1 <= hit.velocity <= 127


def test_to_dict_is_plain_data(rhythm):
    data = rhythm.to_dict()
    assert data["range"] == [BASS_LOW, BASS_HIGH]
    assert data["drum_notes"] == DRUM_NOTES
    assert len(data["bass"]) == len(data["drums"]) == len(rhythm.bass)
    assert data["bass"][0][0] == {
        "midi": rhythm.bass[0][0].midi, "duration": 2,
    }
    first_hit = rhythm.drums[0][0]
    assert data["drums"][0][0] == {
        "eighth": first_hit.eighth,
        "drum": first_hit.drum,
        "velocity": first_hit.velocity,
    }


# ---------------------------------------------------------------------------
# The record: five tracks, everything released, everything ends together
# ---------------------------------------------------------------------------

def _parsed_full(song, head, rhythm):
    chunks = _chunks(render(song, head, rhythm))
    return chunks[0], [_decode_track(body) for _tag, body in chunks[1:]]


@pytest.fixture(scope="module")
def full_band(song, rhythm):
    from changes.head import sing
    return _parsed_full(song, sing(song), rhythm)


def test_the_full_band_is_five_tracks(full_band):
    (tag, body), tracks = full_band
    assert tag == b"MThd"
    assert int.from_bytes(body[2:4], "big") == 5 == len(tracks)


def test_rhythm_without_a_head_still_renders(song, rhythm):
    chunks = _chunks(render(song, None, rhythm))
    assert len(chunks) == 5  # MThd + conductor, piano, bass, drums


def test_every_track_ends_together(song, full_band):
    _header, tracks = full_band
    end = len(song.chords) * BAR_TICKS
    for track in tracks:
        last_tick, kind, (meta_kind, _p) = track[-1]
        assert (kind, meta_kind, last_tick) == ("meta", 0x2F, end)


def test_bass_track_walks_straight_quarters(rhythm, full_band):
    _header, tracks = full_band
    notes = _notes(tracks[3])  # conductor, piano, voice, bass, drums
    expected, eighth = [], 0
    for bar in rhythm.bass:
        for note in bar:
            tick = eighth * PPQ // 2  # even eighths: straight and swung agree
            expected.append((tick, tick + note.duration * PPQ // 2, note.midi))
            eighth += note.duration
    assert [(on, off, midi) for on, off, midi, _v in notes] == expected


def test_drum_track_swings_and_releases_every_hit(rhythm, full_band):
    _header, tracks = full_band
    notes = _notes(tracks[4])  # _notes asserts nothing rings unreleased
    expected = sorted(
        (swung_tick(i * EIGHTHS_PER_BAR + hit.eighth), DRUM_NOTES[hit.drum])
        for i, bar in enumerate(rhythm.drums)
        for hit in bar
    )
    assert sorted((on, midi) for on, _off, midi, _v in notes) == expected


def test_drum_hits_never_cross_their_barline(rhythm, full_band):
    _header, tracks = full_band
    for on, off, _midi, _vel in _notes(tracks[4]):
        assert off <= (on // BAR_TICKS + 1) * BAR_TICKS


def test_adding_the_rhythm_section_changed_no_existing_track(song, full_band):
    from changes.head import sing
    _header, tracks = full_band
    trio = _chunks(render(song, sing(song)))
    duo_tracks = [_decode_track(body) for _tag, body in trio[1:]]
    assert tracks[:3] == duo_tracks
