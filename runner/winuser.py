"""Start a process as another Windows user (the app user) and stop all of that user's processes."""
import ctypes
import os
import subprocess
from ctypes import wintypes as w

advapi = ctypes.WinDLL("advapi32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)


class StartupInfo(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("lpReserved", w.LPWSTR), ("lpDesktop", w.LPWSTR), ("lpTitle", w.LPWSTR),
                ("x", w.DWORD), ("y", w.DWORD), ("xs", w.DWORD), ("ys", w.DWORD), ("xc", w.DWORD), ("yc", w.DWORD),
                ("fill", w.DWORD), ("flags", w.DWORD), ("show", w.WORD), ("cbReserved2", w.WORD),
                ("lpReserved2", ctypes.c_void_p), ("hin", w.HANDLE), ("hout", w.HANDLE), ("herr", w.HANDLE)]


class ProcessInfo(ctypes.Structure):
    _fields_ = [("hProcess", w.HANDLE), ("hThread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


advapi.CreateProcessWithLogonW.argtypes = [w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, w.DWORD, w.LPCWSTR, w.LPWSTR, w.DWORD,
                                           ctypes.c_void_p, w.LPCWSTR, ctypes.POINTER(StartupInfo),
                                           ctypes.POINTER(ProcessInfo)]
k32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
k32.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]


class Proc:
    def __init__(self, handle):
        self.handle = handle

    def poll(self):
        if k32.WaitForSingleObject(self.handle, 0) != 0:
            return None
        code = w.DWORD()
        k32.GetExitCodeProcess(self.handle, ctypes.byref(code))
        return code.value

    def wait(self, seconds):
        k32.WaitForSingleObject(self.handle, int(seconds * 1000))
        return self.poll()


def spawn(user, password, argv, cwd):
    info, proc = StartupInfo(), ProcessInfo()
    info.cb = ctypes.sizeof(info)
    line = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
    # 1 = load the user's profile; 0x08000000 = no window; no environment given = the user's own
    if not advapi.CreateProcessWithLogonW(user, ".", password, 1, None, line, 0x08000000, None, cwd,
                                          ctypes.byref(info), ctypes.byref(proc)):
        raise ctypes.WinError(ctypes.get_last_error())
    return Proc(proc.hProcess)


def kill_user(user):
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                    "Get-Process -IncludeUserName | Where-Object { $_.UserName -like '*\\%s' } | Stop-Process -Force" % user],
                   capture_output=True, env=env, timeout=60)
