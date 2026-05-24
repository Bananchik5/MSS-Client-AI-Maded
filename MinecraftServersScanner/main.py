#!/usr/bin/env python3
"""Minecraft Toolkit Ultimate — полное приложение."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.app import run

if __name__ == "__main__":
    run()
