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
    try:
        from ui.app import JapanesePracticeApp

        app = JapanesePracticeApp()
        app.mainloop()
    except Exception:
        import traceback

        err = traceback.format_exc()
        try:
            import tkinter as tk
            from tkinter import messagebox

            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("日语修行助手启动失败", err[-1800:])
            root.destroy()
        except Exception:
            print(err, file=sys.stderr)
        raise


if __name__ == "__main__":
    main()