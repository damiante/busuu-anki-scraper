#!/usr/bin/env python3
"""Build all the Busuu Anki decks from the JSON exports in the current folder.

Usage:
    python busuu_all_to_anki.py

Runs each converter, which finds its own busuu_<type>_*.json. If one fails
(e.g. its export is missing) the others still run, and the exit code is 1.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = ["busuu_vocab_to_anki.py", "busuu_grammar_to_anki.py", "busuu_dialogues_to_anki.py"]

failed = []
for script in SCRIPTS:
    print(f"== {script}", file=sys.stderr)
    if subprocess.run([sys.executable, os.path.join(HERE, script)]).returncode:
        failed.append(script)

if failed:
    sys.exit(f"Failed: {', '.join(failed)}")
