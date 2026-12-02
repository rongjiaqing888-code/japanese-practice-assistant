"""日语修行助手 — entry point."""

from __future__ import annotations

import sys
from pathlib import Path


def _ensure_import_path() -> None:
    root = Path(__file__).resolve().parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))


def main() -> None:
    _ensure_import_path()
    from ui.app import JapanesePracticeApp

    app = JapanesePracticeApp()
    app.mainloop()


if __name__ == "__main__":
    main()