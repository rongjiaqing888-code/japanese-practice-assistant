"""Cross-platform two-finger / mouse-wheel scrolling."""

from __future__ import annotations

import sys
from typing import Any, Callable, Optional

_review_handlers: list[Callable[[Any, Any], bool]] = []
_installed = False
_pending: dict[int, int] = {}
_flush_ids: dict[int, str] = {}
_wndproc_keep: list[Any] = []


def register_gesture(handler: Callable[[Any, Any], bool]) -> None:
    if handler not in _review_handlers:
        _review_handlers.append(handler)


def unregister_gesture(handler: Callable[[Any, Any], bool]) -> None:
    if handler in _review_handlers:
        _review_handlers.remove(handler)


def widget_under_pointer(root: Any, event: Any) -> Optional[Any]:
    x = int(getattr(event, "x_root", 0) or 0)
    y = int(getattr(event, "y_root", 0) or 0)
    candidates = [getattr(event, "widget", None), root]
    for base in candidates:
        if base is None:
            continue
        if isinstance(base, str):
            try:
                base = root.nametowidget(base)
            except Exception:
                continue
        try:
            hit = base.winfo_containing(x, y)
            if hit is not None:
                return hit
        except Exception:
            continue
    w = getattr(event, "widget", None)
    return None if isinstance(w, str) else w


def belongs_to(widget: Any, ancestor: Any) -> bool:
    seen: set[int] = set()
    cur = widget
    while cur is not None and id(cur) not in seen:
        if cur == ancestor:
            return True
        seen.add(id(cur))
        cur = getattr(cur, "master", None)
    return False


def find_scroll_canvas(widget: Any) -> Optional[Any]:
    seen: set[int] = set()
    cur = widget
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        canvas = getattr(cur, "_parent_canvas", None)
        if canvas is not None:
            return canvas
        owner = getattr(cur, "scroll_by", None)
        if callable(owner) and getattr(cur, "_parent_canvas", None) is not None:
            return cur._parent_canvas
        try:
            cls = str(cur.winfo_class())
        except Exception:
            cls = ""
        if cls.lower() == "canvas" and callable(getattr(cur, "yview", None)):
            return cur
        cur = getattr(cur, "master", None)
    return None


def find_smooth_frame(widget: Any) -> Optional[Any]:
    seen: set[int] = set()
    cur = widget
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if callable(getattr(cur, "scroll_by", None)):
            return cur
        cur = getattr(cur, "master", None)
    return None


def _native_text(widget: Any) -> bool:
    cur = widget
    for _ in range(8):
        if cur is None:
            return False
        try:
            cls = str(cur.winfo_class())
        except Exception:
            cls = ""
        if cls in {"Text", "Listbox"}:
            return True
        cur = getattr(cur, "master", None)
    return False


def scroll_steps(event: Any) -> int:
    delta = int(getattr(event, "delta", 0) or 0)
    num = getattr(event, "num", None)
    if num == 4:
        return -1
    if num == 5:
        return 1
    if delta == 0:
        return 0
    if sys.platform == "darwin":
        # macOS two-finger: small signed deltas, natural direction
        step = -int(delta)
        if step == 0:
            step = -1 if delta > 0 else 1
        return step
    # Windows mouse wheel is usually ±120; precision pads send smaller bursts.
    if abs(delta) >= 120:
        return -1 if delta > 0 else 1
    return -1 if delta > 0 else 1


def scroll_canvas(canvas: Any, event: Any) -> None:
    steps = scroll_steps(event)
    if not steps:
        return
    queue_canvas_scroll(canvas, steps)


def queue_canvas_scroll(canvas: Any, steps: int) -> None:
    key = id(canvas)
    _pending[key] = _pending.get(key, 0) + steps
    if key in _flush_ids:
        return
    try:
        _flush_ids[key] = canvas.after(16, lambda c=canvas, k=key: _flush_canvas(c, k))
    except Exception:
        _flush_canvas(canvas, key)


def _flush_canvas(canvas: Any, key: int) -> None:
    _flush_ids.pop(key, None)
    steps = _pending.pop(key, 0)
    if not steps:
        return
    try:
        canvas.configure(yscrollincrement=24)
    except Exception:
        pass
    try:
        canvas.yview_scroll(steps, "units")
    except Exception:
        try:
            canvas.yview("scroll", steps, "units")
        except Exception:
            pass


def enable_win_compositing(window: Any) -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        hwnd = int(window.winfo_id())
        user32 = ctypes.windll.user32
        GWL_EXSTYLE = -20
        WS_EX_COMPOSITED = 0x02000000
        WS_EX_LAYERED = 0x00080000
        get_long = getattr(user32, "GetWindowLongPtrW", None) or user32.GetWindowLongW
        set_long = getattr(user32, "SetWindowLongPtrW", None) or user32.SetWindowLongW
        style = get_long(hwnd, GWL_EXSTYLE)
        # COMPOSITED reduces child-window tearing; avoid LAYERED which can blank CTk.
        set_long(hwnd, GWL_EXSTYLE, style | WS_EX_COMPOSITED)
        _ = WS_EX_LAYERED
    except Exception:
        pass


def _install_win32_wheel_hook(root: Any) -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
    except Exception:
        return

    WM_MOUSEWHEEL = 0x020A
    WM_MOUSEHWHEEL = 0x020E
    user32 = ctypes.windll.user32
    GWLP_WNDPROC = -4

    LRESULT = ctypes.c_longlong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_long
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    set_long = getattr(user32, "SetWindowLongPtrW", None) or user32.SetWindowLongW
    call_proc = getattr(user32, "CallWindowProcW")

    def dispatch_delta(delta: int) -> None:
        class E:
            pass

        fake = E()
        fake.delta = delta
        fake.num = None
        fake.widget = root
        try:
            fake.x_root = root.winfo_pointerx()
            fake.y_root = root.winfo_pointery()
        except Exception:
            fake.x_root = 0
            fake.y_root = 0
        handle_wheel(root, fake)

    def make_proc(old_ptr: int) -> Any:
        @WNDPROC
        def wndproc(hwnd, msg, wparam, lparam):
            if msg in (WM_MOUSEWHEEL, WM_MOUSEHWHEEL):
                delta = ctypes.c_short((wparam >> 16) & 0xFFFF).value
                if msg == WM_MOUSEWHEEL and delta:
                    try:
                        root.after_idle(lambda d=delta: dispatch_delta(d))
                    except Exception:
                        pass
            return call_proc(WNDPROC(old_ptr) if False else old_ptr, hwnd, msg, wparam, lparam)

        return wndproc

    try:
        hwnd = wintypes.HWND(int(root.winfo_id()))
        old = set_long(hwnd, GWLP_WNDPROC, 0)
        set_long(hwnd, GWLP_WNDPROC, old)
        proc = make_proc(old)
        _wndproc_keep.append(proc)
        set_long(hwnd, GWLP_WNDPROC, proc)
    except Exception:
        return


def handle_wheel(root: Any, event: Any) -> Optional[str]:
    target = widget_under_pointer(root, event)
    for handler in list(_review_handlers):
        try:
            if handler(event, target):
                return "break"
        except Exception:
            continue
    if target is None or _native_text(target):
        return None
    smooth = find_smooth_frame(target)
    if smooth is not None:
        smooth.scroll_by(scroll_steps(event))
        return "break"
    canvas = find_scroll_canvas(target)
    if canvas is None:
        return None
    scroll_canvas(canvas, event)
    return "break"


def install(root: Any) -> None:
    global _installed
    if _installed:
        return
    _installed = True

    def on_wheel(event: Any) -> Optional[str]:
        return handle_wheel(root, event)

    root.bind_all("<MouseWheel>", on_wheel, add="+")
    root.bind_all("<Button-4>", on_wheel, add="+")
    root.bind_all("<Button-5>", on_wheel, add="+")
    try:
        root.after(200, lambda: enable_win_compositing(root))
    except Exception:
        pass
    # Win32 subclass is easy to crash Tk; keep bind_all + coalesced canvas as the safe path.
