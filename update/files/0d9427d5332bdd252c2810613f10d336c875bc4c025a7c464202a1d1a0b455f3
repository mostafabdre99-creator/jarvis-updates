import os

import psutil

from backend.registry import tool


@tool("system_status", "CPU, memory, battery, disk, and the heaviest apps.")
def system_status(ctx):
    gb = 1024 ** 3
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage(os.environ.get("SystemDrive", "") + os.sep if os.name == "nt" else "/")
    battery = getattr(psutil, "sensors_battery", lambda: None)()
    apps = {}
    for p in psutil.process_iter(["name", "memory_info"]):
        if p.info["memory_info"]:
            name = (p.info["name"] or "?").removesuffix(".exe")
            apps[name] = apps.get(name, 0) + p.info["memory_info"].rss
    return {"heaviest_apps": [{"app": n, "memory_gb": round(m / gb, 1)} for n, m in sorted(apps.items(), key=lambda x: -x[1])[:5]],
            "cpu_pct": psutil.cpu_percent(interval=0.3),
            "memory_pct": mem.percent, "memory_free_gb": round(mem.available / gb, 1),
            "disk_used_pct": disk.percent, "disk_free_gb": round(disk.free / gb, 1),
            "battery": {"pct": round(battery.percent), "charging": bool(battery.power_plugged)} if battery else "لا توجد بطارية"}
