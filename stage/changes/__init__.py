"""Changes — a procedural jazz standard generator.

The band builds an instrument: give it a seed, it writes you a tune.
"""

from changes.theory import Chord, note_name, pitch_class
from changes.progression import Song, compose

__all__ = ["Chord", "Song", "compose", "note_name", "pitch_class"]
