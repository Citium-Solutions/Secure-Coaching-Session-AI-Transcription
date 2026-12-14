"""Being a good neighbour while transcribing: Windows priority, staying awake, and battery state."""

from __future__ import annotations

import sys

IS_WIN = sys.platform == "win32"
_ES_CONTINUOUS = 0x80000000
_ES_SYSTEM_REQUIRED = 0x00000001
_BELOW_NORMAL = 0x00004000
_NORMAL = 0x00000020


def set_busy(on: bool) -> None:
    """While a long job runs: keep the computer from going to sleep, and let other programs go first.

    Below-normal priority means Windows gives the processor to your other programs (Word, Zoom, the
    browser) whenever they need it, and to the transcriber the rest of the time. On an idle computer
    the transcription runs just as fast. Call this from the screen thread: Windows ties the
    'stay awake' request to the thread that makes it.
    """
    if not IS_WIN:
        return
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        k32.SetThreadExecutionState.argtypes = [ctypes.c_uint32]
        k32.SetThreadExecutionState.restype = ctypes.c_uint32
        k32.SetThreadExecutionState(_ES_CONTINUOUS | (_ES_SYSTEM_REQUIRED if on else 0))
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k32.SetPriorityClass(k32.GetCurrentProcess(), _BELOW_NORMAL if on else _NORMAL)
    except Exception:
        pass


_battery_cache: tuple[float, bool | None] = (0.0, None)


def on_battery() -> bool | None:
    """True if a laptop is running on battery, False if plugged in, None if unknown. Checked at most every 30 s."""
    global _battery_cache
    import time
    now = time.monotonic()
    if now - _battery_cache[0] < 30 and _battery_cache[0]:
        return _battery_cache[1]
    _battery_cache = (now, _read_battery())
    return _battery_cache[1]


def _read_battery() -> bool | None:
    if not IS_WIN:
        return None
    try:
        import ctypes

        class SYSTEM_POWER_STATUS(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                        ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                        ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
        st = SYSTEM_POWER_STATUS()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
            return None
        if st.BatteryFlag == 128:          # no system battery: a desktop
            return False
        return {0: True, 1: False}.get(st.ACLineStatus)
    except Exception:
        return None
