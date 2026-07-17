from changes.progression import compose
from changes.theory import Chord
from changes.voicing import (
    HIGH,
    LOW,
    initial_voicing,
    next_voicing,
    total_movement,
    voice_lead,
)


def test_initial_voicing_covers_chord_tones():
    chord = Chord(0, "maj7")
    voicing = initial_voicing(chord)
    assert sorted(n % 12 for n in voicing) == sorted(chord.pitch_classes)


def test_voicings_stay_in_register():
    for seed in range(10):
        song = compose("Db", bars=16, seed=seed)
        for voicing in song.voicings:
            assert all(LOW <= n <= HIGH for n in voicing)


def test_every_voicing_realizes_its_chord():
    for seed in range(10):
        song = compose("A", bars=16, seed=seed)
        for chord, voicing in zip(song.chords, song.voicings):
            assert sorted(n % 12 for n in voicing) == sorted(chord.pitch_classes)
            assert len(set(voicing)) == 4  # four distinct voices


def test_voices_move_smoothly():
    """No voice leaps more than a tritone, except when squeezed at the
    register edges (where the nearer chord tone is out of range); even
    then the leap stays inside an octave. The voicing as a whole moves
    at most 16 semitones between bars."""
    for seed in range(10):
        song = compose("C", bars=16, seed=seed)
        for prev, cur in zip(song.voicings, song.voicings[1:]):
            assert total_movement(list(prev), list(cur)) <= 16
            for a, b in zip(prev, cur):
                leap = abs(a - b)
                squeezed = min(a, b) <= LOW + 6 or max(a, b) >= HIGH - 6
                assert leap <= 6 or (squeezed and leap <= 11)


def test_repeated_chord_holds_still():
    chord = Chord(5, "maj7")
    voicing = initial_voicing(chord)
    assert next_voicing(voicing, chord) == voicing


def test_voice_lead_empty_and_single():
    assert voice_lead([]) == []
    single = voice_lead([Chord(7, "7")])
    assert len(single) == 1
