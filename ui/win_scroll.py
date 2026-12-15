"""Two-finger / mouse-wheel scrolling for CTk on Windows and Mac.

Windows sends MouseWheel to the *focused* widget (often the search box), and
precision touchpads sometimes never reach Tk at all. We therefore:
- always resolve the widget from the pointer, not event.widget
- register scrollable frames by screen rect
- on Windows, install a low-level mouse hook for WM_MOUSEWHEEL
"""

from __future__ import annotations

import sys
import threading
import time
import weakref
from collections import deque
from typing import Any, Callable, Optional

_review_handlers: list[Callable[[Any, Any], bool]] = []
_installed = False
_pending: dict[int, int] = {}
_flush_ids: dict[int, str] = {}
_scrollers: list[weakref.ReferenceType[Any]] = []
_root: Any = None
_hook = None
_msg_hook = None
_hook_proc = None
_msg_proc = None
_last_dispatch = 0.0
_last_sig: tuple[Any, ...] = ()
_last_hook_dispatch = 0.0
_ctk_patched = False

# Windows hook callbacks must NEVER touch Tk. Tcl/Tk is not thread-safe and
# calling into it from a hook context can deadlock or kill the UI thread.
# Hooks only append raw wheel data here; a timer on the Tk thread drains it.
_wheel_queue: deque[tuple[int, int, int]] = deque()
_queue_lock = threading.Lock()
_pump_id: Optional[str] = None


def register_gesture(handler: Callable[[Any, Any], bool]) -> None:
    if handler not in _review_handlers:
        _review_handlers.append(handler)


def unregister_gesture(handler: Callable[[Any, Any], bool]) -> None:
    if handler in _review_handlers:
        _review_handlers.remove(handler)


def register_scroller(widget: Any) -> None:
    _scrollers[:] = [r for r in _scrollers if r() is not None]
    for r in _scrollers:
        if r() is widget:
            _bind_scroller_wheel(widget)
            return
    try:
        _scrollers.append(weakref.ref(widget))
    except TypeError:
        return
    _bind_scroller_wheel(widget)


def _on_bound_wheel(event: Any) -> Optional[str]:
    if _root is None:
        return None
    return handle_wheel(_root, event)


def _bind_scroller_wheel(widget: Any) -> None:
    targets = [widget]
    for name in ("_parent_canvas", "_parent_frame", "_scrollable_frame"):
        child = getattr(widget, name, None)
        if child is not None:
            targets.append(child)
    canvas = _canvas_of(widget)
    if canvas is not None:
        targets.append(canvas)
    seen: set[int] = set()
    for w in targets:
        if w is None or id(w) in seen:
            continue
        seen.add(id(w))
        try:
            w.bind("<MouseWheel>", _on_bound_wheel, add="+")
            w.bind("<Button-4>", _on_bound_wheel, add="+")
            w.bind("<Button-5>", _on_bound_wheel, add="+")
        except Exception:
            pass


def _pointer_xy(root: Any, event: Any = None) -> tuple[int, int]:
    if event is not None:
        xr = getattr(event, "x_root", None)
        yr = getattr(event, "y_root", None)
        if xr is not None and yr is not None:
            try:
                return int(xr), int(yr)
            except (TypeError, ValueError):
                pass
    try:
        return int(root.winfo_pointerx()), int(root.winfo_pointery())
    except Exception:
        return 0, 0


def widget_under_pointer(root: Any, event: Any = None) -> Optional[Any]:
    x, y = _pointer_xy(root, event)
    try:
        hit = root.winfo_containing(x, y)
        if hit is not None:
            return hit
    except Exception:
        pass
    return None


def belongs_to(widget: Any, ancestor: Any) -> bool:
    seen: set[int] = set()
    cur = widget
    while cur is not None and id(cur) not in seen:
        if cur == ancestor:
            return True
        seen.add(id(cur))
        cur = getattr(cur, "master", None)
    return False


def _canvas_of(scroller: Any) -> Optional[Any]:
    canvas = getattr(scroller, "_parent_canvas", None)
    if canvas is not None:
        return canvas
    try:
        if str(scroller.winfo_class()).lower() == "canvas":
            return scroller
    except Exception:
        pass
    return None


def find_scroll_canvas(widget: Any) -> Optional[Any]:
    seen: set[int] = set()
    cur = widget
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        canvas = _canvas_of(cur)
        if canvas is not None:
            return canvas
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


def _scroller_at(x: int, y: int) -> Optional[Any]:
    best = None
    best_area = 10**18
    live: list[weakref.ReferenceType[Any]] = []
    for ref in _scrollers:
        w = ref()
        if w is None:
            continue
        live.append(ref)
        try:
            if not w.winfo_ismapped():
                continue
            x0, y0 = int(w.winfo_rootx()), int(w.winfo_rooty())
            wdt, hgt = int(w.winfo_width()), int(w.winfo_height())
        except Exception:
            continue
        if wdt < 8 or hgt < 8:
            continue
        if x0 <= x < x0 + wdt and y0 <= y < y0 + hgt:
            area = wdt * hgt
            if area < best_area:
                best, best_area = w, area
    _scrollers[:] = live
    return best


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
        step = -int(delta)
        if step == 0:
            step = -1 if delta > 0 else 1
        return step
    # Windows: ±120 per notch; precision pads send ±10..±120.
    if abs(delta) >= 80:
        n = int(round(abs(delta) / 120.0)) or 1
        return -n if delta > 0 else n
    return -1 if delta > 0 else 1


def scroll_canvas(canvas: Any, event: Any) -> None:
    steps = scroll_steps(event)
    if not steps:
        return
    queue_canvas_scroll(canvas, steps)


def queue_canvas_scroll(canvas: Any, steps: int) -> None:
    if not steps:
        return
    try:
        canvas.configure(yscrollincrement=36)
        canvas.yview_scroll(int(steps), "units")
        return
    except Exception:
        pass
    key = id(canvas)
    _pending[key] = _pending.get(key, 0) + steps
    if key in _flush_ids:
        return
    try:
        _flush_ids[key] = canvas.after(1, lambda c=canvas, k=key: _flush_canvas(c, k))
    except Exception:
        _flush_canvas(canvas, key)


def _flush_canvas(canvas: Any, key: int) -> None:
    _flush_ids.pop(key, None)
    steps = _pending.pop(key, 0)
    if not steps:
        return
    try:
        canvas.configure(yscrollincrement=28)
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
    return


def _point_in_app(x: int, y: int) -> bool:
    if _scroller_at(x, y) is not None:
        return True
    root = _root
    if root is None:
        return False
    windows = [root]
    try:
        windows.extend(w for w in root.winfo_children() if str(w.winfo_class()).lower() == "toplevel")
    except Exception:
        pass
    for win in windows:
        try:
            x0, y0 = int(win.winfo_rootx()), int(win.winfo_rooty())
            wdt, hgt = int(win.winfo_width()), int(win.winfo_height())
        except Exception:
            continue
        if x0 <= x < x0 + wdt and y0 <= y < y0 + hgt:
            return True
    return False


def _enqueue_win_wheel(delta: int, x: int, y: int) -> None:
    """Called from OS hook callbacks only. Must not touch Tk."""
    if not delta:
        return
    with _queue_lock:
        if len(_wheel_queue) < 512:
            _wheel_queue.append((int(delta), int(x), int(y)))


def _dispatch_win_wheel(delta: int, x: int, y: int) -> None:
    """Called from the Tk thread only (via _pump_wheel_queue)."""
    root = _root
    if root is None or not delta:
        return
    if not _point_in_app(x, y):
        return

    class E:
        pass

    fake = E()
    fake.delta = int(delta)
    fake.num = None
    fake.widget = root
    fake.x_root = int(x)
    fake.y_root = int(y)
    handle_wheel(root, fake, from_hook=True)


def _pump_wheel_queue() -> None:
    global _pump_id
    root = _root
    if root is None:
        _pump_id = None
        return
    drained: list[tuple[int, int, int]] = []
    with _queue_lock:
        while _wheel_queue:
            drained.append(_wheel_queue.popleft())
    if drained:
        # Precision touchpads emit many small deltas per gesture. Sum them into
        # one displacement so none are lost to the per-event dedup guard, and
        # clamp so a single fast flick cannot jump hundreds of rows.
        total = sum(d for d, _x, _y in drained)
        if total:
            steps = int(round(abs(total) / 120.0)) or 1
            steps = min(steps, 8)
            signed = -120 * steps if total < 0 else 120 * steps
            _x, _y = drained[-1][1], drained[-1][2]
            try:
                _dispatch_win_wheel(signed, _x, _y)
            except Exception:
                pass
    try:
        _pump_id = root.after(16, _pump_wheel_queue)
    except Exception:
        _pump_id = None


def _start_pump(root: Any) -> None:
    global _pump_id
    if not sys.platform == "win32":
        return
    if _pump_id is not None:
        return
    try:
        _pump_id = root.after(16, _pump_wheel_queue)
    except Exception:
        _pump_id = None


def _patch_ctk_scroll() -> None:
    global _ctk_patched
    if _ctk_patched:
        return
    try:
        from customtkinter.windows.widgets.ctk_scrollable_frame import CTkScrollableFrame
    except Exception:
        return
    _ctk_patched = True
    orig = CTkScrollableFrame._check_if_valid_scroll

    def _check(self, widget):  # type: ignore[no-untyped-def]
        try:
            frame = getattr(self, "_parent_frame", self)
            x, y = int(frame.winfo_pointerx()), int(frame.winfo_pointery())
            x0, y0 = int(frame.winfo_rootx()), int(frame.winfo_rooty())
            wdt, hgt = int(frame.winfo_width()), int(frame.winfo_height())
            if x0 <= x < x0 + wdt and y0 <= y < y0 + hgt:
                return True
        except Exception:
            pass
        try:
            return orig(self, widget)
        except Exception:
            return False

    def _wheel(self, event):  # type: ignore[no-untyped-def]
        if _root is not None:
            handle_wheel(_root, event)
        return "break"

    CTkScrollableFrame._check_if_valid_scroll = _check
    CTkScrollableFrame._mouse_wheel_all = _wheel


def _install_ll_hook(root: Any) -> None:
    global _hook, _msg_hook, _hook_proc, _msg_proc
    if sys.platform != "win32":
        return
    if _hook and _msg_hook:
        return
    try:
        import ctypes
        from ctypes import wintypes
    except Exception:
        return

    WH_MOUSE_LL = 14
    WH_GETMESSAGE = 3
    WM_MOUSEWHEEL = 0x020A
    WM_POINTERWHEEL = 0x024E
    HC_ACTION = 0
    PM_REMOVE = 0x0001
    ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong
    LRESULT = ctypes.c_ssize_t

    class POINT(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    class MSLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [
            ("pt", POINT),
            ("mouseData", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class MSG(ctypes.Structure):
        _fields_ = [
            ("hwnd", ctypes.c_void_p),
            ("message", wintypes.UINT),
            ("wParam", ctypes.c_size_t),
            ("lParam", ctypes.c_ssize_t),
            ("time", wintypes.DWORD),
            ("pt", POINT),
        ]

    HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.SetWindowsHookExW.restype = ctypes.c_void_p
    user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, ctypes.c_void_p, wintypes.DWORD]
    user32.CallNextHookEx.restype = LRESULT
    user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    hmod = ctypes.c_void_p(int(getattr(sys, "dllhandle", 0) or 0))

    if _hook_proc is None:

        @HOOKPROC
        def ll_proc(n_code, wparam, lparam):
            try:
                if int(n_code) >= HC_ACTION and int(wparam) == WM_MOUSEWHEEL:
                    info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                    delta = ctypes.c_short((info.mouseData >> 16) & 0xFFFF).value
                    _enqueue_win_wheel(delta, int(info.pt.x), int(info.pt.y))
            except Exception:
                pass
            return user32.CallNextHookEx(None, n_code, wparam, lparam)

        _hook_proc = ll_proc

    if _msg_proc is None:

        @HOOKPROC
        def msg_proc(n_code, wparam, lparam):
            try:
                if int(n_code) >= HC_ACTION and int(wparam) == PM_REMOVE:
                    msg = ctypes.cast(lparam, ctypes.POINTER(MSG)).contents
                    if int(msg.message) in (WM_MOUSEWHEEL, WM_POINTERWHEEL):
                        delta = ctypes.c_short((int(msg.wParam) >> 16) & 0xFFFF).value
                        _enqueue_win_wheel(delta, int(msg.pt.x), int(msg.pt.y))
            except Exception:
                pass
            return user32.CallNextHookEx(None, n_code, wparam, lparam)

        _msg_proc = msg_proc

    if not _hook:
        _hook = user32.SetWindowsHookExW(WH_MOUSE_LL, _hook_proc, hmod, 0)
        if not _hook:
            _hook = user32.SetWindowsHookExW(WH_MOUSE_LL, _hook_proc, None, 0)
    if not _msg_hook:
        tid = kernel32.GetCurrentThreadId()
        _msg_hook = user32.SetWindowsHookExW(WH_GETMESSAGE, _msg_proc, None, tid)


def handle_wheel(root: Any, event: Any, from_hook: bool = False) -> Optional[str]:
    global _last_dispatch, _last_sig, _last_hook_dispatch
    if from_hook:
        # Hook events are already coalesced into one displacement per pump.
        # Mark the hook as live so the native duplicate below can be dropped,
        # and skip the per-event dedup (it used to swallow touchpad bursts).
        _last_hook_dispatch = time.perf_counter()
    else:
        now = time.perf_counter()
        # A physical scroll reaches us twice on Windows: once via the OS hook
        # and once via Tk's native binding. If the hook just dispatched, drop
        # this native echo. If the hook is not delivering (hook blocked/failed),
        # _last_hook_dispatch stays stale and the native path becomes the
        # fallback, so scrolling still works.
        if (
            sys.platform == "win32"
            and (_hook or _msg_hook)
            and (now - _last_hook_dispatch) < 0.12
        ):
            return "break"
        x, y = _pointer_xy(root, event)
        delta = int(getattr(event, "delta", 0) or 0)
        sig = (delta, x // 4, y // 4)
        if sig == _last_sig and (now - _last_dispatch) < 0.008:
            return "break"
        _last_sig = sig
        _last_dispatch = now
    x, y = _pointer_xy(root, event)

    target = widget_under_pointer(root, event)
    for handler in list(_review_handlers):
        try:
            if handler(event, target):
                return "break"
        except Exception:
            continue
    if target is not None and _native_text(target):
        return None
    smooth = find_smooth_frame(target) if target is not None else None
    if smooth is not None:
        smooth.scroll_by(scroll_steps(event))
        return "break"
    canvas = find_scroll_canvas(target) if target is not None else None
    if canvas is None:
        hit = _scroller_at(x, y)
        if hit is not None:
            canvas = _canvas_of(hit) or find_scroll_canvas(hit)
    if canvas is None:
        # Pointer over toolbar/sidebar: still scroll the main list if any.
        live = [r() for r in _scrollers if r() is not None]
        mapped = []
        for w in live:
            try:
                if w.winfo_ismapped() and int(w.winfo_height()) > 40:
                    mapped.append(w)
            except Exception:
                continue
        if mapped:
            mapped.sort(key=lambda w: int(w.winfo_width()) * int(w.winfo_height()), reverse=True)
            canvas = _canvas_of(mapped[0])
    if canvas is None:
        return None
    scroll_canvas(canvas, event)
    return "break"


def install(root: Any) -> None:
    global _installed, _root
    _root = root
    _patch_ctk_scroll()

    def on_wheel(event: Any) -> Optional[str]:
        return handle_wheel(root, event)

    if not _installed:
        _installed = True
        root.bind_all("<MouseWheel>", on_wheel, add="+")
        root.bind_all("<Shift-MouseWheel>", on_wheel, add="+")
        root.bind_all("<Button-4>", on_wheel, add="+")
        root.bind_all("<Button-5>", on_wheel, add="+")
        for cls in ("Canvas", "Frame", "Label", "Button", "Toplevel", "Entry", "Text"):
            try:
                root.bind_class(cls, "<MouseWheel>", on_wheel, add="+")
            except Exception:
                pass
    if sys.platform == "win32":
        _start_pump(root)
        _install_ll_hook(root)
        try:
            root.after(50, lambda: _install_ll_hook(root))
            root.after(400, lambda: _install_ll_hook(root))
        except Exception:
            pass
