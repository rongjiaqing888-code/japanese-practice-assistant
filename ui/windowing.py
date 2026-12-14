"""Keep dialogs above the main window on Windows."""

from __future__ import annotations

from typing import Any, Optional


def present_dialog(win: Any, parent: Optional[Any] = None) -> None:
    try:
        held = win.grab_current()
        if held is not None:
            held.grab_release()
    except Exception:
        pass
    if parent is not None:
        try:
            win.transient(parent)
        except Exception:
            pass

    def show() -> None:
        try:
            if not win.winfo_exists():
                return
            win.deiconify()
            win.lift()
            win.attributes("-topmost", True)
            win.focus_force()
            win.after(350, lambda: win.attributes("-topmost", False) if win.winfo_exists() else None)
        except Exception:
            pass

    try:
        win.after(1, show)
        win.after(90, show)
    except Exception:
        show()
