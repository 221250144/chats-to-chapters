"""Run from any working directory using the code shipped with this skill."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from chat_yearbook.cli import main

    raise SystemExit(main())
