"""Put a process and all its children in a Windows job, so none survives."""
import ctypes
from ctypes import wintypes as w

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateJobObjectW.restype = w.HANDLE
k32.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
k32.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
k32.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
k32.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]


class Basic(ctypes.Structure):
    _fields_ = [("a", w.LARGE_INTEGER), ("b", w.LARGE_INTEGER), ("LimitFlags", w.DWORD),
                ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", w.DWORD),
                ("f", ctypes.c_size_t), ("g", w.DWORD), ("h", w.DWORD)]


class Extended(ctypes.Structure):
    _fields_ = [("Basic", Basic), ("Io", ctypes.c_ulonglong * 6),
                ("m", ctypes.c_size_t * 4)]


def new_job(proc):
    job = k32.CreateJobObjectW(None, None)
    info = Extended()
    info.Basic.LimitFlags = 0x2000  # kill on close
    if not (job and k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
            and k32.AssignProcessToJobObject(job, int(proc._handle))):
        raise OSError("job")
    return job


def kill_job(job):
    k32.TerminateJobObject(job, 1)
