"""Evite les processus orphelins : le serveur s'arrete si le lanceur qui l'a demarre disparait.

Le lanceur passe son PID dans SYSON_PARENT_PID. La fermeture d'un navigateur n'est PAS un signal d'arret fiable ;
en revanche, si le lanceur est ferme, tue ou plante, ce thread arrete le serveur dans les secondes qui suivent.
"""
from __future__ import annotations

import logging
import os
import sys
import threading
import time
from collections.abc import Callable

log = logging.getLogger("syson.watchdog")
_started = False


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform.startswith("win"):                       # pragma: no cover (non teste hors Windows)
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.windll.kernel32                    # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(0x1000, False, pid)    # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = wintypes.DWORD()
        ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel32.CloseHandle(handle)
        return bool(ok) and code.value == 259                # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def watch(parent_pid: int, exit_fn: Callable[[int], None] = os._exit, interval: float = 2.0,
          alive: Callable[[int], bool] = pid_alive) -> None:
    """Boucle bloquante : appelle exit_fn(0) des que le parent n'existe plus."""
    while True:
        time.sleep(interval)
        if not alive(parent_pid):
            log.warning("Lanceur (pid %s) disparu : arret du serveur.", parent_pid)
            exit_fn(0)
            return


def ensure_parent_watchdog() -> bool:
    """Demarre la surveillance une seule fois par processus si SYSON_PARENT_PID est defini."""
    global _started
    raw = os.getenv("SYSON_PARENT_PID", "")
    if _started or not raw.isdigit():
        return False
    _started = True
    threading.Thread(target=watch, args=(int(raw),), daemon=True, name="syson-parent-watchdog").start()
    return True
