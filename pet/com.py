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
    lib = ctypes.WinDLL("ole32")
    lib.CLSIDFromString.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(GUID)]
    lib.CLSIDFromString.restype = HRESULT
    result = GUID()
    lib.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(result))
    return result


def ole32() -> ctypes.WinDLL:
    """加载并配置音频表 / UI Automation 共用的 ole32 入口。"""
    lib = ctypes.WinDLL("ole32")
    lib.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    lib.CoInitializeEx.restype = HRESULT
    lib.CoUninitialize.argtypes = []
    lib.CoCreateInstance.argtypes = [
        ctypes.POINTER(GUID),
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(GUID),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    lib.CoCreateInstance.restype = HRESULT
    lib.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    return lib


def vcall(ptr, index, restype, argtypes, *args):
    table = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    func = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(table[index])
    return func(ptr, *args)


def release(ptr) -> None:
    if ptr:
        vcall(ptr, 2, ctypes.c_ulong, [])
