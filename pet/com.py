"""Windows COM 小工具：音频表和 UI Automation 共用的最小调用层。"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

HRESULT = ctypes.c_long


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def guid(text: str) -> GUID:
    ole32 = ctypes.WinDLL("ole32")
    ole32.CLSIDFromString.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(GUID)]
    ole32.CLSIDFromString.restype = HRESULT
    result = GUID()
    ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(result))
    return result


def vcall(ptr, index, restype, argtypes, *args):
    table = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    func = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(table[index])
    return func(ptr, *args)


def release(ptr) -> None:
    if ptr:
        vcall(ptr, 2, ctypes.c_ulong, [])
