"""Win32 Job Object for a trusted launcher gated on its standard input."""

import ctypes as c
from ctypes import wintypes as w


class BasicLimitInformation(c.Structure):
    _fields_ = [
        ("per_process_time", c.c_longlong), ("per_job_time", c.c_longlong), ("limit_flags", w.DWORD),
        ("minimum_working_set", c.c_size_t), ("maximum_working_set", c.c_size_t),
        ("active_process_limit", w.DWORD), ("affinity", c.c_size_t),
        ("priority_class", w.DWORD), ("scheduling_class", w.DWORD),
    ]


class IOCounters(c.Structure):
    _fields_ = [(name, c.c_ulonglong) for name in (
        "read_operations", "write_operations", "other_operations", "read_bytes", "write_bytes", "other_bytes",
    )]


class ExtendedLimitInformation(c.Structure):
    _fields_ = [
        ("basic", BasicLimitInformation), ("io", IOCounters), ("process_memory_limit", c.c_size_t),
        ("job_memory_limit", c.c_size_t), ("peak_process_memory", c.c_size_t), ("peak_job_memory", c.c_size_t),
    ]


JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
PROCESS_SET_QUOTA = 0x0100
PROCESS_TERMINATE = 0x0001


def _api():
    dll = c.WinDLL("kernel32", use_last_error=True)
    for name, result, arguments in (
        ("CreateJobObjectW", w.HANDLE, (c.c_void_p, w.LPCWSTR)),
        ("SetInformationJobObject", w.BOOL, (w.HANDLE, c.c_int, c.c_void_p, w.DWORD)),
        ("OpenProcess", w.HANDLE, (w.DWORD, w.BOOL, w.DWORD)),
        ("AssignProcessToJobObject", w.BOOL, (w.HANDLE, w.HANDLE)),
        ("CloseHandle", w.BOOL, (w.HANDLE,)),
    ):
        function = getattr(dll, name)
        function.restype = result
        function.argtypes = arguments
    return dll


class WindowsJob:
    def __init__(self):
        self.api = _api()
        self.handle = self.api.CreateJobObjectW(None, None)
        if not self.handle:
            raise c.WinError(c.get_last_error())
        limits = ExtendedLimitInformation()
        limits.basic.limit_flags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.api.SetInformationJobObject(
            self.handle, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, c.byref(limits), c.sizeof(limits),
        ):
            error = c.WinError(c.get_last_error())
            self.close()
            raise error

    def attach(self, pid: int) -> None:
        child = self.api.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)
        if not child:
            raise c.WinError(c.get_last_error())
        try:
            if not self.api.AssignProcessToJobObject(self.handle, child):
                raise c.WinError(c.get_last_error())
        finally:
            self.api.CloseHandle(child)

    def close(self) -> None:
        if self.handle:
            if not self.api.CloseHandle(self.handle):
                raise c.WinError(c.get_last_error())
            self.handle = None
