"""نوافذ Windows ولوحة المفاتيح، عبر واجهات النظام مباشرة. لا يُستورد إلا على Windows."""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from dataclasses import dataclass

user32, kernel32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
try:
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))   # إحداثيات حقيقية مهما كان تكبير الشاشة
except (AttributeError, OSError):
    pass
_PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [_PROC, wintypes.LPARAM]
for _name, _args, _res in (("GetWindowTextLengthW", [wintypes.HWND], ctypes.c_int), ("IsWindowVisible", [wintypes.HWND], wintypes.BOOL),
                           ("IsIconic", [wintypes.HWND], wintypes.BOOL), ("SetForegroundWindow", [wintypes.HWND], wintypes.BOOL),
                           ("GetForegroundWindow", [], wintypes.HWND), ("ShowWindow", [wintypes.HWND, ctypes.c_int], wintypes.BOOL),
                           ("GetWindowTextW", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
                           ("GetClassNameW", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
                           ("GetWindowThreadProcessId", [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
                           ("PostMessageW", [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM], wintypes.BOOL)):
    getattr(user32, _name).argtypes, getattr(user32, _name).restype = _args, _res
kernel32.OpenProcess.argtypes, kernel32.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


@dataclass
class Window:
    hwnd: int
    title: str
    exe: str       # اسم البرنامج دون .exe، بحروف صغيرة
    minimized: bool


def title(hwnd: int) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def path_of(hwnd: int) -> str:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)
    if not h:
        return ""
    try:
        buf, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        return buf.value if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
    finally:
        kernel32.CloseHandle(h)


def exe_of(hwnd: int) -> str:
    return path_of(hwnd).rsplit("\\", 1)[-1].rsplit(".", 1)[0].lower()


class _Monitor(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("all", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


def fills_screen(hwnd: int) -> bool:
    """نافذة بلا إطار تغطي الشاشة كلها بما فيها شريط المهام."""
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    m = _Monitor(ctypes.sizeof(_Monitor))
    if not user32.GetMonitorInfoW(wintypes.HANDLE(user32.MonitorFromWindow(wintypes.HWND(hwnd), 2)), ctypes.byref(m)):
        return False
    l, t, r, b = rect(hwnd)
    return l <= m.all.left and t <= m.all.top and r >= m.all.right and b >= m.all.bottom


def exclusive_fullscreen() -> bool:
    state = ctypes.c_int()
    return ctypes.WinDLL("shell32").SHQueryUserNotificationState(ctypes.byref(state)) == 0 and state.value == 3


def windows() -> list[Window]:
    """النوافذ الظاهرة، من الأقرب إلى المستخدم إلى الأبعد."""
    out: list[Window] = []

    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd) and (t := title(hwnd)) and t != "Jarvis HUD":
            out.append(Window(hwnd, t, exe_of(hwnd), bool(user32.IsIconic(hwnd))))
        return True
    user32.EnumWindows(_PROC(each), 0)
    return out


def rect(hwnd: int) -> tuple[int, int, int, int]:
    r = wintypes.RECT()
    user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


user32.WindowFromPoint.argtypes, user32.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
user32.GetAncestor.argtypes, user32.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND


def top_at(x: int, y: int) -> int:
    """النافذة الرئيسية الظاهرة عند هذه النقطة."""
    h = user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
    return (user32.GetAncestor(h, 2) or h) if h else 0


def foreground() -> int:
    return user32.GetForegroundWindow() or 0


def focus(hwnd: int, wait: float = 0.6) -> bool:
    """يجلب النافذة إلى الأمام، ويعيد True فقط إن صارت أمام المستخدم فعلًا."""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # استعادة
    end = time.monotonic() + wait
    while foreground() != hwnd:
        if time.monotonic() > end:
            return False
        key(0xFC)  # Windows يمنع برنامجًا في الخلفية من التقديم؛ مفتاح بلا أثر يرفع المنع
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.03)
    return True


# ---------- لوحة المفاتيح والماوس ----------
class _Key(ctypes.Structure):
    _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


class _Mouse(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


class _Union(ctypes.Union):
    _fields_ = [("ki", _Key), ("mi", _Mouse)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _Union)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
MARK = 0x4A525653   # نضعها على كل إدخال نرسله، فنميزه عن إدخال المستخدم
VK = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "enter": 0x0D, "tab": 0x09, "escape": 0x1B, "esc": 0x1B, "space": 0x20,
      "backspace": 0x08, "delete": 0x2E, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26,
      "right": 0x27, "down": 0x28, "insert": 0x2D, **{f"f{i}": 0x6F + i for i in range(1, 13)},
      **{c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"},
      "-": 0xBD, "=": 0xBB, "+": 0xBB, ",": 0xBC, ".": 0xBE, "/": 0xBF}
_EXTENDED = {0x2E, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x5B}


def _send(items: list[_Input]) -> None:
    arr = (_Input * len(items))(*items)
    if user32.SendInput(len(items), arr, ctypes.sizeof(_Input)) != len(items):
        raise OSError("رفض Windows الإدخال؛ قد تكون النافذة تعمل بصلاحيات المسؤول.")


def _k(vk: int = 0, scan: int = 0, flags: int = 0) -> _Input:
    return _Input(1, _Union(ki=_Key(vk, scan, flags | (1 if vk in _EXTENDED else 0), 0, MARK)))


def key(vk: int) -> None:
    _send([_k(vk), _k(vk, flags=2)])


def parse_combo(combo: str) -> list[int]:
    keys = [VK.get(p.strip()) for p in combo.lower().replace(" ", "").split("+") if p] if combo.strip() != "+" else [VK["+"]]
    if not keys or None in keys:
        raise ValueError(combo)
    return keys


def press(combo: str) -> None:
    """مثل ctrl+shift+t"""
    keys = parse_combo(combo)
    _send([_k(v) for v in keys] + [_k(v, flags=2) for v in reversed(keys)])


def type_text(text: str) -> None:
    """يكتب بالأحرف نفسها، فلا يتأثر بلغة لوحة المفاتيح."""
    for part in (text[i:i + 40] for i in range(0, len(text), 40)):
        items = []
        for unit in memoryview(part.encode("utf-16-le")).cast("H"):
            items += [_k(scan=unit, flags=4), _k(scan=unit, flags=6)]
        _send(items)
        time.sleep(0.01)


def cursor() -> tuple[int, int]:
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def mouse(flags: int, data: int = 0) -> None:
    _send([_Input(0, _Union(mi=_Mouse(0, 0, data & 0xFFFFFFFF, flags, 0, MARK)))])


def move(x: int, y: int) -> None:
    user32.SetCursorPos(int(x), int(y))


def click(x: int, y: int, right: bool = False, double: bool = False) -> None:
    move(x, y)
    time.sleep(0.03)
    down, up = (8, 16) if right else (2, 4)
    for _ in range(2 if double else 1):
        mouse(down)
        mouse(up)
