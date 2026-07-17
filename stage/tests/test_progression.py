import json

import pytest

from changes.progression import compose
from changes.theory import Chord, pitch_class


def test_deterministic_for_same_seed():
    a = compose("C", bars=16, seed=42)
    b = compose("C", bars=16, seed=42)
    assert a == b


def test_different_seeds_differ_somewhere():
    charts = {compose("C", bars=16, seed=s).chords for s in range(8)}
    assert len(charts) > 1


def test_requested_length():
    for bars in (4, 8, 12, 16, 32):
        assert len(compose("F", bars=bars, seed=1).chords) == bars


def test_too_short_rejected():
    with pytest.raises(ValueError):
        compose("C", bars=3, seed=1)


def test_starts_on_tonic():
    for seed in range(20):
        song = compose("Eb", bars=16, seed=seed)
        first = song.chords[0]
        assert first.root == pitch_class("Eb")
        assert first.quality == "maj7"


def test_ends_with_cadence_home():
    """Last chord is the tonic maj7; the chord before it is a dominant
    that resolves to it - either V7 or its tritone substitute (bII7)."""
    for seed in range(20):
        for key in ("C", "Bb", "F#"):
            song = compose(key, bars=16, seed=seed)
            tonic = pitch_class(key)
            assert song.chords[-1] == Chord(tonic, "maj7")
            penult = song.chords[-2]
            assert penult.quality == "7"
            assert penult.root in {(tonic + 7) % 12, (tonic + 1) % 12}


def test_all_chords_are_functional():
    """Every chord is either diatonic to the key or a dominant 7th
    (secondary dominants and tritone subs are the only outsiders)."""
    for seed in range(20):
        song = compose("G", bars=16, seed=seed)
        tonic = pitch_class("G")
        diatonic_roots = {(tonic + off) % 12 for off in (0, 2, 4, 5, 7, 9, 11)}
        for chord in song.chords:
            assert chord.quality == "7" or chord.root in diatonic_roots, chord.symbol


def test_song_records_seed_even_when_random():
    song = compose("C", bars=8)
    replay = compose("C", bars=8, seed=song.seed)
    assert replay.chords == song.chords


def test_key_accepts_int_or_name():
    assert compose(10, bars=8, seed=5).chords == compose("Bb", bars=8, seed=5).chords


def test_leadsheet_shape():
    song = compose("C", bars=16, seed=7)
    sheet = song.leadsheet()
    lines = sheet.splitlines()
    assert len(lines) == 4  # 16 bars, 4 to a line
    assert all(line.startswith("| ") and line.endswith(" |") for line in lines)
    assert song.chords[0].symbol in lines[0]


def test_to_dict_is_json_serializable_and_complete():
    song = compose("Ab", bars=8, seed=99)
    data = json.loads(song.to_json())
    assert data["key"] == "Ab"
    assert data["seed"] == 99
    assert len(data["bars"]) == 8
    for bar in data["bars"]:
        assert set(bar) == {"symbol", "root", "quality", "pitch_classes", "voicing"}
        assert len(bar["voicing"]) == 4


def test_title_is_deterministic():
    assert compose("C", seed=3).title == compose("C", seed=3).title
