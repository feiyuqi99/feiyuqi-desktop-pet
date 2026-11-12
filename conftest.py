"""pytest 公共配置：Windows 受限令牌下让 ``tmp_path`` 可用。

背景（失败根因）
----------------
DSH 的 workspace-write 沙箱用受限令牌（restricted token）运行进程。
Windows CRT 在 ``os.mkdir(path, 0o700)`` 时会生成一个显式安全描述符
（切断继承，只保留 SYSTEM / Administrators / OWNER RIGHTS）；而受限令牌
的第二遍 restricting SID 交集检查在这些 ACE 里找不到任何可用项，于是
pytest 的 ``tmp_path``（固定用 ``mode=0o700`` 建目录）连创建它的进程自己
都无权访问：``PermissionError: [WinError 5]``，所有用到 ``tmp_path`` /
``tmp_path_factory`` 的夹具直接 error，pytest 会话收尾还会二次崩溃。

上游记录：
- https://github.com/python/cpython/issues/157876
- https://github.com/deepseek-ai/deepseek-harness/discussions/463

修复范围
--------
只在本进程令牌确实携带 restricted SID 时生效：把 ``os.mkdir`` 的
``mode=0o700`` 放宽为默认 mode（Windows 上目录权限仍由父目录继承的 ACL
决定，0o700 本来也只是额外收紧）。普通（非受限）进程完全不受影响，测试
用例本身不需要任何改动。
"""
from __future__ import annotations

import os
import sys

# TOKEN_INFORMATION_CLASS 里的取值，见 winnt.h：TokenRestrictedSids = 11。
_TOKEN_RESTRICTED_SIDS = 11

# GetTokenInformation / OpenProcessToken 的固定参数。
_TOKEN_QUERY = 0x0008
_ERROR_INSUFFICIENT_BUFFER = 122


def _token_group_count(kind: int) -> int:
    """返回当前进程令牌中某类 SID 组的数量，查询失败返回 0。"""
    import ctypes
    from ctypes import wintypes

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    advapi32.OpenProcessToken.argtypes = (
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE),
    )
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.GetTokenInformation.argtypes = (
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    )
    advapi32.GetTokenInformation.restype = wintypes.BOOL

    token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(
        kernel32.GetCurrentProcess(), _TOKEN_QUERY, ctypes.byref(token)
    ):
        return 0
    try:
        size = wintypes.DWORD()
        if advapi32.GetTokenInformation(token, kind, None, 0, ctypes.byref(size)):
            return 0
        if ctypes.get_last_error() != _ERROR_INSUFFICIENT_BUFFER:
            return 0
        if size.value < ctypes.sizeof(wintypes.DWORD):
            return 0
        buffer = ctypes.create_string_buffer(size.value)
        if not advapi32.GetTokenInformation(
            token, kind, ctypes.cast(buffer, ctypes.c_void_p), size,
            ctypes.byref(size),
        ):
            return 0
        # TOKEN_GROUPS 的第一个字段就是 GroupCount（DWORD）。
        return ctypes.cast(buffer, ctypes.POINTER(wintypes.DWORD))[0]
    finally:
        kernel32.CloseHandle(token)


def _is_restricted_process() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return _token_group_count(_TOKEN_RESTRICTED_SIDS) > 0
    except Exception:  # 查询失败时保持原行为，绝不让测试因补丁而失败
        return False


def _relax_directory_mode() -> None:
    """把 ``os.mkdir`` 的 0o700 请求放宽为默认 mode（仅受限令牌下调用）。"""
    if getattr(os.mkdir, "_dsh_mode_compat", False):
        return
    original = os.mkdir

    def mkdir(path, mode=0o777, *, dir_fd=None):
        return original(path, 0o777 if mode == 0o700 else mode, dir_fd=dir_fd)

    mkdir._dsh_mode_compat = True  # type: ignore[attr-defined]
    os.mkdir = mkdir  # type: ignore[assignment]


if _is_restricted_process():
    _relax_directory_mode()
