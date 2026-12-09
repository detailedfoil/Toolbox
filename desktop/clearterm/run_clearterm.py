"""Starts ClearTerm (this is the file PyInstaller turns into ClearTerm.exe)."""
import sys

from clearterm.app import main

if __name__ == "__main__":
    sys.exit(main())
