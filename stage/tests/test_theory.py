import pytest

from changes.theory import (
    Chord,
    NOTE_NAMES,
    diatonic_chord,
    note_name,
    pitch_class,
    secondary_dominant,
    tritone_substitute,
)


def test_pitch_class_roundtrip():
    for pc in range(12):
        assert pitch_class(note_name(pc)) == pc


def test_pitch_class_accepts_sharps_and_case():
    assert pitch_class("C#") == pitch_class("Db") == 1
    assert pitch_class("f#") == 6
    assert pitch_class("bb") == 10


def test_pitch_class_rejects_garbage():
    with pytest.raises(ValueError):
        pitch_class("H")
    with pytest.raises(ValueError):
        pitch_class("")


def test_chord_tones_cmaj7():
    assert Chord(0, "maj7").pitch_classes == (0, 4, 7, 11)  # C E G B


def test_chord_tones_dm7():
    assert Chord(2, "m7").pitch_classes == (2, 5, 9, 0)  # D F A C


def test_chord_tones_g7():
    assert Chord(7, "7").pitch_classes == (7, 11, 2, 5)  # G B D F


def test_chord_symbol():
    assert Chord(10, "7").symbol == "Bb7"
    assert Chord(6, "m7b5").symbol == "Gbm7b5"


def test_unknown_quality_rejected():
    with pytest.raises(ValueError):
        Chord(0, "power")


def test_transpose_wraps():
    assert Chord(10, "maj7").transpose(4).root == 2
    assert Chord(3, "m7").transpose(-5).root == 10


def test_diatonic_chords_in_c():
    expected = ["Cmaj7", "Dm7", "Em7", "Fmaj7", "G7", "Am7", "Bm7b5"]
    got = [diatonic_chord(0, d).symbol for d in range(1, 8)]
    assert got == expected


def test_diatonic_chords_transpose_with_key():
    # ii of Bb major is Cm7
    assert diatonic_chord(pitch_class("Bb"), 2).symbol == "Cm7"


def test_secondary_dominant_is_fifth_above():
    dm7 = Chord(2, "m7")
    assert secondary_dominant(dm7).symbol == "A7"


def test_tritone_substitute_shares_guide_tones():
    g7 = Chord(7, "7")
    sub = tritone_substitute(g7)
    assert sub.symbol == "Db7"
    # The 3rd and 7th of G7 (B, F) are the 7th and 3rd of Db7.
    guide = {g7.pitch_classes[1], g7.pitch_classes[3]}
    assert guide == {sub.pitch_classes[1], sub.pitch_classes[3]}


def test_tritone_substitute_only_on_dominants():
    with pytest.raises(ValueError):
        tritone_substitute(Chord(0, "maj7"))


def test_note_names_cover_all_twelve():
    assert len(NOTE_NAMES) == 12
    assert len(set(NOTE_NAMES)) == 12
