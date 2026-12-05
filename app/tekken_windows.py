"""Read-only Windows keyboard/window signals for a user-selected replay."""

import ctypes
import os
from ctypes import wintypes
from pathlib import PureWindowsPath

GAME_EXECUTABLES = {"polaris-win64-shipping.exe", "tekken 8.exe"}
ARM_KEY = 0x77  # F8
STOP_KEY = 0x78  # F9


class ReplayControls:
    def __init__(self):
        if os.name != "nt":
            raise OSError("Tekken replay capture requires Windows.")
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.user.GetForegroundWindow.restype = wintypes.HWND
        self.user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        self.user.GetAsyncKeyState.argtypes = (ctypes.c_int,)
        self.user.GetAsyncKeyState.restype = wintypes.SHORT
        self.kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        self.kernel.OpenProcess.restype = wintypes.HANDLE
        self.kernel.QueryFullProcessImageNameW.argtypes = (
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
        )
        self.kernel.CloseHandle.argtypes = (wintypes.HANDLE,)

    def foreground_is_tekken(self) -> bool:
        window = self.user.GetForegroundWindow()
        if not window:
            return False
        process_id = wintypes.DWORD()
        self.user.GetWindowThreadProcessId(window, ctypes.byref(process_id))
        process = self.kernel.OpenProcess(0x1000, False, process_id)
        if not process:
            return False
        try:
            size = wintypes.DWORD(32768)
            name = ctypes.create_unicode_buffer(size.value)
            if not self.kernel.QueryFullProcessImageNameW(process, 0, name, ctypes.byref(size)):
                return False
            return PureWindowsPath(name.value).name.lower() in GAME_EXECUTABLES
        finally:
            self.kernel.CloseHandle(process)

    def arm_down(self) -> bool:
        return bool(self.user.GetAsyncKeyState(ARM_KEY) & 0x8000)

    def stop_down(self) -> bool:
        return bool(self.user.GetAsyncKeyState(STOP_KEY) & 0x8000)
