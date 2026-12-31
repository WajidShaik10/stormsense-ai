"""Vercel starts here. Everything is in online.py."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from online import app  # noqa: E402,F401
