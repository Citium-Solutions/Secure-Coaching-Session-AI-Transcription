"""What this computer can do: a hardware check, a speed estimate and model recommendations.

Used by the installer and the model manager, and by the app to estimate how long a
transcription will take. Nothing here is sent anywhere. The results are kept in
machine.json in the install folder; they describe the computer, not you or your sessions.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import struct
import sys
import time
from pathlib import Path

IS_WIN = sys.platform == "win32"

# ---------------------------------------------------------------------------------------------
# Reference measurements, taken on a test computer using 2 processor threads, with this version's
# settings (int8 models; beam search for Standard and Highest accuracy, greedy for Light).
#
# PROBE_REF: seconds the Standard model needs for the 5-second test clip that ships with the app.
# The installer times the same clip on your computer; the ratio scales everything below.
PROBE_REF = 6.5

# Minutes of work per hour of recording on the test computer, for the whole job (finding speech,
# telling speakers apart and transcribing): (English, other languages). Other languages take longer
# because the models write more pieces per word.
REF_MINUTES = {
    "whisper-turbo": (26, 30),
    "whisper-large-v3": (51, 91),
    "whisper-small": (15, 19),
}
# English translation of an hour-long session (about 9,000 words).
REF_TRANSLATE_MINUTES = 4.5

# Memory the whole app uses while each model works, in GB (measured).
PEAK_GB = {"whisper-turbo": 2.7, "whisper-large-v3": 5.3, "whisper-small": 1.1, "translate": 2.8}

FILE_NAME = "machine.json"


# --------------------------------------------------------------------------- hardware facts

def _cpu_name() -> str:
    if IS_WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                return " ".join(str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).split())
        except OSError:
            pass
    else:
        try:
            with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as f:
                for line in f:
                    if line.lower().startswith("model name"):
                        return " ".join(line.split(":", 1)[1].split())
        except OSError:
            pass
    return platform.processor() or "Unknown processor"


def _physical_cores() -> int | None:
    if IS_WIN:
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            fn = k32.GetLogicalProcessorInformationEx
            fn.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
            fn.restype = wintypes.BOOL
            size = wintypes.DWORD(0)
            fn(0, None, ctypes.byref(size))              # 0 = RelationProcessorCore: one record per core
            if not size.value:
                return None
            buf = ctypes.create_string_buffer(size.value)
            if not fn(0, buf, ctypes.byref(size)):
                return None
            n, off = 0, 0
            while off + 8 <= size.value:
                rel, rec = struct.unpack_from("<II", buf.raw, off)
                if rec <= 0:
                    break
                n += rel == 0
                off += rec
            return n or None
        except Exception:
            return None
    try:
        cores = set()
        phys = core = None
        with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("physical id"):
                    phys = line.split(":")[1].strip()
                elif line.startswith("core id"):
                    core = line.split(":")[1].strip()
                elif not line.strip():
                    if core is not None:
                        cores.add((phys, core))
                    phys = core = None
        return len(cores) or None
    except OSError:
        return None


def _ram_gb() -> float | None:
    if IS_WIN:
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return st.ullTotalPhys / 2 ** 30
        except Exception:
            return None
        return None
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30
    except (ValueError, OSError, AttributeError):
        return None


def _windows_name() -> str:
    if not IS_WIN:
        return f"{platform.system()} {platform.release()}"
    try:
        build = sys.getwindowsversion().build
        return f"Windows {'11' if build >= 22000 else '10'} (build {build})"
    except Exception:
        return "Windows"


def free_gb(path) -> float | None:
    p = Path(path)
    while not p.exists() and p != p.parent:
        p = p.parent
    try:
        return shutil.disk_usage(p).free / 1e9
    except OSError:
        return None


def facts(install_dir=None) -> dict:
    """Processor, memory and disk. Takes well under a second."""
    return {
        "system": _windows_name(),
        "cpu": _cpu_name(),
        "threads": os.cpu_count() or 0,
        "cores": _physical_cores(),
        "ram_gb": _ram_gb(),
        "free_gb": free_gb(install_dir or Path.home()),
    }


def threads_used(setting: int = 0) -> int:
    """Mirrors the engine: about half the processor's threads, between 2 and 8."""
    if setting and setting > 0:
        return int(setting)
    logical = os.cpu_count() or 4
    return max(2, min(8, logical // 2 if logical >= 4 else logical))


# --------------------------------------------------------------------------- speed

def ratio(probe_s: float | None) -> float | None:
    """How much slower (above 1) or faster (below 1) than the test computer."""
    return probe_s / PROBE_REF if probe_s and probe_s > 0 else None


def minutes_per_hour(key: str, probe_s: float | None, english: bool | None = None) -> tuple[float, float] | None:
    """Estimated minutes of work for an hour of recording: (low, high)."""
    r = ratio(probe_s)
    if r is None:
        return None
    if key == "translate":
        m = REF_TRANSLATE_MINUTES * r
        return m * 0.8, m * 1.3
    if key not in REF_MINUTES:
        return None
    en, other = REF_MINUTES[key]
    if english is True:
        lo, hi = en, en
    elif english is False:
        lo, hi = other, other
    else:
        lo, hi = en, other
    return lo * r * 0.85, hi * r * 1.2


def _round_minutes(m: float) -> int:
    if m < 10:
        return max(1, round(m))
    if m < 60:
        return int(5 * round(m / 5))
    return int(10 * round(m / 10))


def _dur(m: int) -> str:
    if m < 60:
        return f"{m} minute{'s' if m != 1 else ''}"
    h, mm = divmod(m, 60)
    return f"{h} hour{'s' if h > 1 else ''}" + (f" {mm} minutes" if mm else "")


def describe_range(lo: float, hi: float) -> str:
    """'about 10 to 15 minutes', 'about 1 hour 20 minutes to 2 hours'."""
    a, b = _round_minutes(lo), _round_minutes(hi)
    if a >= b:
        return f"about {_dur(a)}"
    if b < 60:
        return f"about {a} to {b} minutes"
    return f"about {_dur(a)} to {_dur(b)}"


def estimate_job_minutes(key: str, audio_seconds: float, english: bool, settings: dict | None = None,
                         install_dir=None) -> tuple[float, float] | None:
    """Minutes a transcription will take. Uses what this computer actually took before, if known."""
    learned = ((settings or {}).get("speed") or {}).get(key)
    if learned:
        rtf = float(learned)
        m = rtf * audio_seconds / 60
        return m * 0.85, m * 1.2
    data = load(install_dir)
    per_hour = minutes_per_hour(key, (data or {}).get("probe_s"), english)
    if not per_hour:
        return None
    hours = audio_seconds / 3600
    return per_hour[0] * hours, per_hour[1] * hours


def learn(settings: dict, key: str, seconds: float, audio_seconds: float) -> None:
    """Remember how fast this computer really was (a running average), for better estimates."""
    if not key or audio_seconds < 60 or seconds <= 0:
        return
    rtf = seconds / audio_seconds
    speed = dict(settings.get("speed") or {})
    old = speed.get(key)
    speed[key] = round(rtf if not old else 0.6 * float(old) + 0.4 * rtf, 4)
    settings["speed"] = speed


# --------------------------------------------------------------------------- recommendations

def memory_verdict(ram: float | None) -> tuple[str, str]:
    """(level, sentence) about memory. Level is ok, warn or fail."""
    if not ram:
        return "warn", "Memory could not be measured."
    gb = f"{ram:.0f} GB"
    if ram < 3.5:
        return "fail", (f"{gb} of memory is too little: the main speech model needs about 2.7 GB while it works, "
                        "on top of what Windows uses.")
    if ram < 7.0:
        return "warn", (f"{gb} of memory is enough for the Light model; the Standard one will work but may be slow "
                        "unless you close other programs.")
    if ram < 11.0:
        return "ok", f"{gb} of memory is enough for the Standard model and English translation."
    return "ok", f"{gb} of memory is enough for every model."


def recommend(f: dict, probe_s: float | None, other_languages: bool) -> dict:
    """For each optional model: (recommended?, one-sentence reason)."""
    ram = f.get("ram_gb") or 0
    gb = f"{ram:.0f} GB"
    out = {}

    large = minutes_per_hour("whisper-large-v3", probe_s, english=not other_languages)
    if ram and ram < 7.0:
        out["whisper-large-v3"] = (False, f"Not recommended: it needs about 5.3 GB of memory while it works, and "
                                          f"this computer has {gb} in total.")
    elif ram and ram < 11.0:
        out["whisper-large-v3"] = (False, f"Possible but tight: it needs about 5.3 GB of memory while it works and "
                                          f"this computer has {gb}, so close other programs while it runs.")
    elif large and large[1] > 180:
        out["whisper-large-v3"] = (False, "Possible but slow on this computer: an hour of recording would take "
                                          f"{describe_range(*large)}.")
    elif other_languages:
        out["whisper-large-v3"] = (True, "Recommended: you run sessions in other languages, where it is noticeably "
                                         "more accurate, and this computer can run it.")
    else:
        out["whisper-large-v3"] = (False, "Optional: it helps most with languages other than English and with "
                                          "unclear audio.")

    if not other_languages:
        out["translate"] = (False, "Not needed if all your sessions are in English.")
    elif ram and ram < 5.5:
        out["translate"] = (False, f"Not recommended: it needs about 2.8 GB of memory while it works, and this "
                                   f"computer has {gb}.")
    else:
        out["translate"] = (True, "Recommended: you run sessions in other languages, and ICF, a mentor coach or a "
                                  "supervisor may need an English version.")

    turbo = minutes_per_hour("whisper-turbo", probe_s)
    if ram and ram < 7.0:
        out["whisper-small"] = (True, f"Recommended: with {gb} of memory, the Light model (about 1.1 GB while it "
                                      "works) is the reliable choice. It is less accurate.")
    elif turbo and turbo[1] > 75:
        out["whisper-small"] = (True, "Recommended: the Standard model takes longer than the recording itself on "
                                      "this computer; Light takes about half the time, but is less accurate.")
    else:
        out["whisper-small"] = (False, "Not needed: this computer runs the Standard model well.")
    return out


# --------------------------------------------------------------------------- stored results

def _file(install_dir=None) -> Path:
    if install_dir is None:
        from .paths import install_dir as _inst
        install_dir = _inst()
    return Path(install_dir) / FILE_NAME


def load(install_dir=None) -> dict | None:
    try:
        with open(_file(install_dir), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def save(data: dict, install_dir=None) -> None:
    p = _file(install_dir)
    tmp = p.with_suffix(".tmp")
    data = dict(data, checked=time.strftime("%Y-%m-%d"))
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, p)


def summary_lines(f: dict) -> list[str]:
    """Plain lines describing the computer, for the installer and the model manager."""
    lines = [f"System:     {f.get('system', '')}", f"Processor:  {f.get('cpu', '')}"]
    cores, threads = f.get("cores"), f.get("threads")
    if cores or threads:
        bits = []
        if cores:
            bits.append(f"{cores} cores")
        if threads:
            bits.append(f"{threads} threads")
        lines.append("            " + ", ".join(bits) + f"; the app uses {threads_used()} threads")
    if f.get("ram_gb"):
        lines.append(f"Memory:     {f['ram_gb']:.0f} GB")
    if f.get("free_gb") is not None:
        lines.append(f"Disk:       {f['free_gb']:.0f} GB free")
    return lines


def summary_text(f: dict) -> str:
    """One line describing the computer, for windows (proportional fonts do not line up columns)."""
    bits = [f.get("system", ""), f.get("cpu", "")]
    cores, threads = f.get("cores"), f.get("threads")
    if cores and threads:
        bits.append(f"{cores} cores, {threads} threads (the app uses {threads_used()})")
    elif threads:
        bits.append(f"{threads} threads (the app uses {threads_used()})")
    if f.get("ram_gb"):
        bits.append(f"{f['ram_gb']:.0f} GB of memory")
    if f.get("free_gb") is not None:
        bits.append(f"{f['free_gb']:.0f} GB free on disk")
    return "  ·  ".join(b for b in bits if b)
