"""مستوى الصوت ومفاتيح الوسائط. أوامر ثابتة لكل نظام، دون أي shell."""
import subprocess
import sys

from backend.registry import ToolError, tool

VK = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2}


def _run(*cmd):
    try:
        return subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=5).stdout.strip()
    except FileNotFoundError:
        raise ToolError(f"الأداة {cmd[0]} غير مثبتة على هذا الجهاز.")
    except subprocess.SubprocessError:
        raise ToolError("لم يستجب النظام لأمر الوسائط.")


def _win_volume(change):
    import comtypes
    from pycaw.pycaw import AudioUtilities
    comtypes.CoInitialize()
    try:
        vol = AudioUtilities.GetSpeakers().EndpointVolume
        return change(vol)
    finally:
        comtypes.CoUninitialize()


def set_volume(level=None, delta=None, mute=None) -> int | None:
    if sys.platform == "win32":
        def change(v):
            if mute is not None:
                v.SetMute(int(mute), None)
            if delta is not None or level is not None:
                now = v.GetMasterVolumeLevelScalar() * 100
                v.SetMasterVolumeLevelScalar(max(0, min(100, level if level is not None else now + delta)) / 100, None)
            return round(v.GetMasterVolumeLevelScalar() * 100)
        return _win_volume(change)
    if sys.platform == "darwin":
        if mute is not None:
            _run("osascript", "-e", f"set volume output muted {'true' if mute else 'false'}")
        now = int(_run("osascript", "-e", "output volume of (get volume settings)"))
        if delta is not None or level is not None:
            now = max(0, min(100, level if level is not None else now + delta))
            _run("osascript", "-e", f"set volume output volume {now}")
        return now
    if mute is not None:
        _run("pactl", "set-sink-mute", "@DEFAULT_SINK@", "1" if mute else "0")
    if level is not None:
        _run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{max(0, min(100, level))}%")
    elif delta is not None:
        _run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{delta:+d}%")
    return level


def press_media(action) -> None:
    if sys.platform == "win32":
        import ctypes
        key = VK[action]
        ctypes.windll.user32.keybd_event(key, 0, 0, 0)
        ctypes.windll.user32.keybd_event(key, 0, 2, 0)
    elif sys.platform == "darwin":
        verb = {"play_pause": "playpause", "next": "next track", "previous": "previous track", "stop": "pause"}[action]
        _run("osascript", "-e", f'tell application "Music" to {verb}')
    else:
        _run("playerctl", {"play_pause": "play-pause"}.get(action, action))


@tool("media_control", "التحكم في مستوى صوت الجهاز وتشغيل الوسائط.",
      {"action": {"type": "string", "enum": ["set_volume", "volume_up", "volume_down", "mute", "unmute",
                                             "play_pause", "next", "previous", "stop"]},
       "value": {"type": "integer", "description": "المستوى من 0 إلى 100 مع set_volume، أو مقدار التغيير"}}, ["action"])
def media_control(ctx, action, value=None):
    if action == "set_volume":
        if value is None:
            raise ToolError("حدد مستوى الصوت.")
        return {"volume_pct": set_volume(level=value)}
    if action in ("volume_up", "volume_down"):
        step = abs(value or 10)
        return {"volume_pct": set_volume(delta=step if action == "volume_up" else -step)}
    if action in ("mute", "unmute"):
        set_volume(mute=action == "mute")
        return {"muted": action == "mute"}
    press_media(action)
    return {"key_sent": action, "note": "أُرسل مفتاح الوسائط. لا يمكن التأكد من استجابة المشغل."}
