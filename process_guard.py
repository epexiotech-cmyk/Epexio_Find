"""
Background Priority Guardrail & Hardware Optimization
Enforces BELOW_NORMAL_PRIORITY_CLASS to keep foreground gaming/work silky smooth.
"""
import os
import sys

def set_low_priority():
    """Sets current process to BELOW_NORMAL_PRIORITY_CLASS on Windows."""
    try:
        import psutil
        p = psutil.Process(os.getpid())
        if sys.platform == "win32":
            p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        else:
            p.nice(10)
        return True
    except Exception:
        # Fallback using Windows ctypes API if psutil isn't installed
        try:
            import ctypes
            # BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
            ctypes.windll.kernel32.SetPriorityClass(
                ctypes.windll.kernel32.GetCurrentProcess(),
                0x00004000
            )
            return True
        except Exception:
            return False

def get_system_stats():
    """Returns real-time CPU and Memory stats for the UI."""
    try:
        import psutil
        return {
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "ram_percent": psutil.virtual_memory().percent,
            "ram_used_gb": round(psutil.virtual_memory().used / (1024 ** 3), 1),
            "ram_total_gb": round(psutil.virtual_memory().total / (1024 ** 3), 1),
        }
    except Exception:
        return {
            "cpu_percent": 0.0,
            "ram_percent": 0.0,
            "ram_used_gb": 0.0,
            "ram_total_gb": 16.0
        }
