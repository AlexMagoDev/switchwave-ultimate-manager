"""Entry point of the Windows executable (PyInstaller)."""

import sys

from shum.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
