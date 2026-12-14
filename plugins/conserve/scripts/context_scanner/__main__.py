"""CLI entrypoint for ``python -m context_scanner`` and ``python context_scanner``.

Run as a directory (the form the bloat-detector modules document), the
package has no parent package, so relative imports fail. That form puts
``scripts/`` on the path and imports the package by name.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

sys.exit(importlib.import_module("context_scanner.cli").main())
