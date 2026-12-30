"""يد Pilot وعينه على Windows: عناصر النافذة الأمامية، والماوس ولوحة المفاتيح، ومراقبة إيقاف المستخدم."""
from __future__ import annotations

import json
import logging
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import uia, win
from .pilot import Item, Screen, Step, combo
from .text import normalize

log = logging.getLogger("jarvis.pilot")
MOVED = 40            # بكسل: حرّك المستخدم الماوس بنفسه
_KINDS = {"Button", "CheckBox", "ComboBox", "Edit", "Hyperlink", "ListItem", "MenuItem", "RadioButton", "Slider", "Spinner", "SplitButton", "TabItem", "TreeItem", "Document", "DataItem"}
_PROPS = (30005, 30003, 30001, 30019, 30004)   # الاسم، النوع، المكان، سرية، النوع المحلي
OCR = Path(__file__).with_name("ocr.ps1")
_SKIP = {"jarvis", "textinputhost"}


class Desktop:
    def __init__(self):
        self.why, self.expect, self.paused, self.own_esc = "", None, False, 0.0
        self._watching = threading.Event()

    # ---------- إيقاف المستخدم ----------
    def begin(self) -> None:
        self.why, self.expect, self.paused = "", win.cursor(), False
        win.user32.GetAsyncKeyState(0x1B)   # ننسى نقرة سابقة
        self._watching.set()
        threading.Thread(target=self._watch, daemon=True, name="pilot-stop").start()

    def end(self) -> None:
        self._watching.clear()

    def stopped(self) -> str:
        return self.why

    def pause(self, on: bool) -> None:
        """أثناء انتظار الموافقة يحتاج المستخدم الماوس ليضغط على الزر."""
        if not on:
            self.expect = win.cursor()
        self.paused = on

    def _watch(self) -> None:
        down, last = False, 0.0
        while self._watching.is_set() and not self.why:
            now, pressed = time.monotonic(), bool(win.user32.GetAsyncKeyState(0x1B) & 0x8001)   # الآن، أو نقرة سريعة منذ آخر فحص
            if pressed and not down and now - self.own_esc > 0.3:
                if now - last < 0.8:
                    self.why = "أوقفتني بمفتاح Esc."
                last = now
            down = pressed
            if not self.paused and self.expect:
                x, y = win.cursor()
                if abs(x - self.expect[0]) + abs(y - self.expect[1]) > MOVED:
                    self.why = "حركت الماوس، فتوقفت."
            time.sleep(0.015)

    # ---------- القراءة ----------
    def _front(self) -> win.Window | None:
        return next((w for w in win.windows() if not w.minimized and w.exe not in _SKIP and w.title != "Program Manager"), None)

    def read(self) -> Screen:
        w = self._front()
        if not w:
            return Screen(title="Desktop", exe="explorer")
        win.focus(w.hwnd)
        s = uia.run(_read, w)
        if len(s.items) < 4:   # برنامج يرسم واجهته بنفسه: نقرأ الكلام الظاهر
            self.words = _ocr(w.hwnd)
            s.texts += [" ".join(x[0] for x in line) for line in self.words][:25]
        else:
            self.words = None
        return s

    def focus(self) -> tuple[str, str, bool]:
        return uia.run(_focused)

    def back(self, s: Screen) -> bool:
        ok = win.focus(s.hwnd, 1.5) if s.hwnd else True
        self.expect = win.cursor()
        return ok

    # ---------- الفعل ----------
    def act(self, step: Step, item: Item | None, s: Screen, text: str) -> str:
        if self.why:
            return "stopped"
        if s.hwnd and win.foreground() != s.hwnd:
            return "the window changed; look again"
        if step.cmd == "press":
            keys = combo(step.text)
            if "esc" in keys:
                self.own_esc = time.monotonic()
            try:
                win.press(keys)
            except ValueError:
                return "unknown key"
            return "ok"
        if step.cmd == "scroll":
            left, top, right, bottom = win.rect(s.hwnd)
            self._move((left + right) // 2, (top + bottom) // 2)
            for _ in range(5):
                win.mouse(0x0800, 120 if step.text == "up" else -120)
                time.sleep(0.03)
            return "ok, new content may be visible: look again"
        if step.cmd == "drag":
            a, b = self._spot(s, step.text), self._spot(s, step.to)
            if not a or not b:
                return "not found on screen"
            self._move(*a)
            win.mouse(2)
            try:
                for i in range(1, 16):
                    if self.why:
                        break
                    self._move(a[0] + (b[0] - a[0]) * i // 15, a[1] + (b[1] - a[1]) * i // 15)
                    time.sleep(0.02)
            finally:
                win.mouse(4)
            return "ok"
        if step.cmd == "type":
            if item and not self._click((item.x, item.y), s):
                return "the field is covered; look again"
            if item:
                time.sleep(0.15)
            if uia.run(_focused)[2]:
                return "refused: this is a password field"
            for part in (text[i:i + 30] for i in range(0, len(text), 30)):
                if self.why or win.foreground() != s.hwnd:
                    return "stopped while typing"
                win.type_text(part)
            return "ok"
        spot = (item.x, item.y) if item else self._spot(s, step.text)
        if not spot:
            return "not found on screen"
        return "ok" if self._click(spot, s, step.right, step.double) else "covered by another window; look again"

    def _move(self, x: int, y: int) -> None:
        self.expect = (x, y)
        win.move(x, y)

    def _click(self, spot, s: Screen, right=False, double=False) -> bool:
        if win.top_at(*spot) != s.hwnd:   # لا ننقر نافذة أخرى ظهرت فوقها
            return False
        self.expect = spot
        win.click(*spot, right=right, double=double)
        return True

    def _spot(self, s: Screen, name: str):
        want = normalize(name)
        for i in s.items:
            if normalize(i.name) == want:
                return i.x, i.y
        words = self.words if self.words is not None else _ocr(s.hwnd)
        for line in words:
            for a in range(len(line)):
                for b in range(a + 1, len(line) + 1):
                    if normalize(" ".join(w[0] for w in line[a:b])) == want:
                        x0, y0 = line[a][1], min(w[2] for w in line[a:b])
                        x1, y1 = line[b - 1][1] + line[b - 1][3], max(w[2] + w[4] for w in line[a:b])
                        return int((min(x0, line[b - 1][1]) + max(x1, line[a][1] + line[a][3])) / 2), int((y0 + y1) / 2)
        return None


def _focused() -> tuple[str, str, bool]:
    import uiautomation as auto
    try:
        c = auto.GetFocusedControl()
        return c.Name or "", c.ControlTypeName.removesuffix("Control"), bool(c.Element.CurrentIsPassword)
    except Exception:
        return "", "", False


def _read(w: win.Window) -> Screen:
    """يقرأ النافذة كلها في نداء واحد. قراءة كل عنصر وحده تأخذ ثواني في صفحة كبيرة."""
    import uiautomation as auto
    from uiautomation import uiautomation as U
    s = Screen(w.hwnd, w.title, w.exe)
    page, rest, texts = [], [], []
    try:
        root = auto.ControlFromHandle(w.hwnd)
        client = U._AutomationClient.instance().IUIAutomation
        req = client.CreateCacheRequest()
        for p in _PROPS:
            req.AddProperty(p)
        req.TreeScope = 7
        req.TreeFilter = client.CreateAndCondition(client.RawViewCondition, client.CreatePropertyCondition(30022, False))
        left, top, right, bottom = win.rect(w.hwnd)
        stack = [(root.Element.BuildUpdatedCache(req), False)]
        seen = 0
        while stack and len(page) + len(rest) < 300 and seen < 6000:
            e, inside = stack.pop()
            seen += 1
            kind = U.ControlTypeNames.get(e.CachedControlType, "").removesuffix("Control")
            r, name = e.CachedBoundingRectangle, (e.CachedName or "").strip()
            x, y = (r.left + r.right) // 2, (r.top + r.bottom) // 2
            visible = r.right > r.left and r.bottom > r.top and left <= x <= right and top <= y <= bottom
            inside = inside or (kind == "Document" and visible)
            if visible and name:
                if kind in _KINDS and not (kind == "Document" and w.exe in ("brave", "chrome", "msedge", "firefox")):
                    (page if inside else rest).append((name, kind, x, y, kind == "Edit" and bool(e.CachedIsPassword)))
                elif kind == "Text" and len(name) <= 200 and any(c.isalnum() for c in name) and name not in texts:
                    texts.append(name)
            elif visible and kind in ("Edit", "Document") and w.exe not in ("brave", "chrome", "msedge", "firefox"):
                rest.append(("(text box)", kind, x, y, bool(e.CachedIsPassword)))
            kids = e.GetCachedChildren()
            if kids:
                stack += [(kids.GetElement(i), inside) for i in range(kids.Length - 1, -1, -1)]
    except Exception as e:   # نافذة أُغلقت أثناء القراءة مثلًا: نكتفي بما قُرئ
        log.warning("قراءة النافذة لم تكتمل: %s %s", type(e).__name__, str(e)[:120])
    known = set()
    for name, kind, x, y, secret in page + rest:
        if (name, x, y) not in known:
            known.add((name, x, y))
            s.items.append(Item(len(s.items) + 1, name, kind, x, y, secret))
    labels = {i.name for i in s.items}
    s.texts = [t for t in texts if t not in labels][:25]
    s.focused, s.focused_kind, s.focused_password = _focused()
    return s


def _ocr(hwnd: int) -> list:
    """كلمات النافذة وأماكنها بقارئ Windows نفسه. الصورة لا تغادر الجهاز وتُحذف فورًا."""
    import mss
    import mss.tools
    left, top, right, bottom = win.rect(hwnd)
    f = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    f.close()
    try:
        with (getattr(mss, "MSS", None) or mss.mss)() as cam:
            shot = cam.grab({"left": left, "top": top, "width": max(1, right - left), "height": max(1, bottom - top)})
        mss.tools.to_png(shot.rgb, shot.size, output=f.name)
        out = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(OCR), f.name],
                             capture_output=True, timeout=12, creationflags=0x08000000).stdout.decode("utf-8", "replace")
        if not out.strip():
            log.info("قارئ النصوص في Windows لم يجد كلامًا")
        return [[[t, x + left, y + top, w, h] for t, x, y, w, h in json.loads(line)] for line in out.splitlines() if line.startswith("[")]
    except Exception:
        return []
    finally:
        Path(f.name).unlink(missing_ok=True)
