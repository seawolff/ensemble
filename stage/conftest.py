import os
import sys

# Make the `changes` package importable no matter where pytest is invoked from.
sys.path.insert(0, os.path.dirname(__file__))
