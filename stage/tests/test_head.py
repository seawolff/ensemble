import json

from changes.head import (
    EIGHTHS_PER_BAR,
    RANGE_HIGH,
    RANGE_LOW,
    CHORD_SCALES,
    leadsheet,
    sing,
)
from changes.progression import compose
from changes.theory import QUALITIES


def _songs(n=12, **kwargs):
    return [compose("Bb", bars=16, seed=s, **kwargs) for s in range(n)]


def test_deterministic_for_same_song():
    song = compose("Eb", bars=16, seed=1959)
    assert sing(song) == sing(song)


def test_different_seeds_sing_differently():
    heads = {sing(compose("C", bars=16, seed=s)).bars for s in range(8)}
    assert len(heads) > 1


def test_one_melody_bar_per_chord_bar():
    for song in _songs():
        assert len(sing(song).bars) == len(song.chords)


def test_every_bar_fills_exactly_one_measure():
    for song in _songs():
        for bar in sing(song).bars:
            assert sum(n.duration for n in bar) == EIGHTHS_PER_BAR


def test_stays_in_a_singers_range():
    for song in _songs():
        for note in sing(song).sounded():
            assert RANGE_LOW <= note.midi <= RANGE_HIGH


def test_each_bar_enters_on_a_chord_tone():
    for song in _songs():
        head = sing(song)
        for chord, bar in zip(song.chords, head.bars):
            first = next(n for n in bar if not n.is_rest)
            assert first.midi % 12 in chord.pitch_classes


def test_final_note_resolves_to_a_stable_tone():
    """The last sounded note is the root, third, or fifth of the last chord."""
    for song in _songs():
        last_chord = song.chords[-1]
        last_note = sing(song).sounded()[-1]
        assert last_note.midi % 12 in last_chord.pitch_classes[:3]


def test_no_unsingable_leaps():
    for song in _songs():
        sounded = sing(song).sounded()
        for a, b in zip(sounded, sounded[1:]):
            assert abs(a.midi - b.midi) <= 12


def test_every_note_scats_and_rests_stay_silent():
    for song in _songs():
        for bar in sing(song).bars:
            for note in bar:
                if note.is_rest:
                    assert note.syllable is None
                else:
                    assert note.syllable and note.syllable.isalpha()


def test_no_syllable_stutters():
    """Consecutive sounded notes never repeat a scat syllable."""
    for song in _songs():
        sounded = sing(song).sounded()
        for a, b in zip(sounded, sounded[1:]):
            assert a.syllable != b.syllable


def test_scales_cover_every_chord_quality():
    assert set(CHORD_SCALES) == set(QUALITIES)


def test_to_dict_is_json_ready_and_faithful():
    song = compose("F", bars=8, seed=7)
    head = sing(song)
    data = json.loads(json.dumps(head.to_dict()))
    assert data["eighths_per_bar"] == EIGHTHS_PER_BAR
    assert len(data["bars"]) == len(song.chords)
    flat = [n for bar in data["bars"] for n in bar if n["midi"] is not None]
    assert [n["midi"] for n in flat] == [n.midi for n in head.sounded()]


def test_leadsheet_stacks_chords_notes_and_scat():
    song = compose("C", bars=16, seed=42)
    head = sing(song)
    text = leadsheet(song, head)
    lines = [l for l in text.splitlines() if l]
    # 16 bars at 4 per line = 4 systems of 3 lines each.
    assert len(lines) == 12
    for chord in song.chords:
        assert chord.symbol in text
    for note in head.sounded():
        assert note.syllable in text
    # Bar lines align within each system.
    for i in range(0, len(lines), 3):
        assert len({l.count("|") for l in lines[i : i + 3]}) == 1
        assert len({len(l) for l in lines[i : i + 3]}) == 1
