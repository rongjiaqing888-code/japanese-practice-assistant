"""Headless-ish UI smoke: vocab cards, settings, onboarding z-order."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _tops(app) -> list:
    found = []
    for w in app.winfo_children():
        try:
            cls = w.winfo_class()
        except Exception:
            continue
        if "toplevel" in str(cls).lower():
            found.append(w)
    return found


def main() -> int:
    from ui.app import JapanesePracticeApp

    app = JapanesePracticeApp()
    app.update()
    app.update_idletasks()
    for _ in range(8):
        app.update()

    n = len(app.db.search_vocabulary())
    cards = app.cards_home.cards_host.winfo_children()
    host_h = int(app.cards_home.cards_host.winfo_reqheight() or 0)
    canvas = getattr(app.cards_home.scroll, "_parent_canvas", None)
    region = canvas.cget("scrollregion") if canvas is not None else ""
    print(f"VOCAB_DB={n}")
    print(f"CARD_WIDGETS={len(cards)}")
    print(f"PAGE_OFFSET={app.cards_home._offset}")
    print(f"CARDS_HOST_H={host_h}")
    print(f"SCROLLREGION={region}")
    if n > 50 and app.cards_home._offset > 50:
        print("WARN_PAGE_TOO_LARGE")
    if canvas is not None:
        from ui.win_scroll import handle_wheel

        before = canvas.yview()
        class _E:
            delta = -240
            widget = canvas
            x_root = int(canvas.winfo_rootx()) + 40
            y_root = int(canvas.winfo_rooty()) + 40

        handle_wheel(app, _E())
        app.update()
        after = canvas.yview()
        print(f"WHEEL_BEFORE={before} WHEEL_AFTER={after}")
        print(f"WHEEL_MOVED={after != before}")
        import ui.win_scroll as ws
        print(f"HOOK={bool(ws._hook)} MSGHOOK={bool(ws._msg_hook)}")
        if sys.platform == "win32":
            import ctypes

            user32 = ctypes.windll.user32
            user32.SetCursorPos(_E.x_root, _E.y_root)
            app.update()
            sys_before = canvas.yview()
            user32.mouse_event(0x0800, 0, 0, ctypes.c_uint32(-240).value, 0)
            for _ in range(20):
                app.update()
            sys_after = canvas.yview()
            print(f"SYS_WHEEL_BEFORE={sys_before} SYS_WHEEL_AFTER={sys_after}")
            print(f"SYS_WHEEL_MOVED={sys_after != sys_before}")

    app._open_settings()
    for _ in range(12):
        app.update()
    settings = [w for w in _tops(app) if "设置" in str(w.title())]
    print(f"SETTINGS_OPEN={len(settings)}")
    if settings:
        w = settings[0]
        print(f"SETTINGS_VIEWABLE={bool(w.winfo_viewable())} MAPPED={bool(w.winfo_ismapped())}")
        try:
            print(f"SETTINGS_TOPMOST={w.attributes('-topmost')}")
        except Exception as e:
            print(f"SETTINGS_TOPMOST_ERR={e}")
        w.destroy()
        app.update()

    app._open_onboarding()
    for _ in range(12):
        app.update()
    tuts = [w for w in _tops(app) if "教程" in str(w.title())]
    print(f"TUTORIAL_OPEN={len(tuts)}")
    if tuts:
        w = tuts[0]
        print(f"TUTORIAL_VIEWABLE={bool(w.winfo_viewable())} MAPPED={bool(w.winfo_ismapped())}")
        try:
            print(f"TUTORIAL_TOPMOST={w.attributes('-topmost')}")
        except Exception as e:
            print(f"TUTORIAL_TOPMOST_ERR={e}")
        w.destroy()

    ok = n > 0 and len(cards) > 0 and host_h > 40 and settings and tuts
    print(f"SMOKE_OK={ok}")
    app.destroy()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
