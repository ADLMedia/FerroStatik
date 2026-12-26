"""API anahtari Windows Kimlik Bilgisi Yoneticisi'nde durur; dosyaya yazilmaz."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

AD = "FerroStatik/Anthropic"


class _Kimlik(ctypes.Structure):
    _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
                ("CredentialBlob", ctypes.POINTER(ctypes.c_char)), ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]


def _api():
    if sys.platform != "win32":
        raise OSError("Anahtar yalnız Windows'ta saklanabilir")
    a = ctypes.WinDLL("advapi32", use_last_error=True)
    a.CredWriteW.argtypes = [ctypes.POINTER(_Kimlik), wintypes.DWORD]
    a.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(_Kimlik))]
    a.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    a.CredFree.argtypes = [ctypes.c_void_p]
    a.CredFree.restype = None
    return a


def yaz(anahtar, ad=AD):
    b = anahtar.encode("utf-8")
    k = _Kimlik(Type=1, TargetName=ad, CredentialBlobSize=len(b), CredentialBlob=ctypes.cast(ctypes.create_string_buffer(b, len(b)), ctypes.POINTER(ctypes.c_char)), Persist=2, UserName="api")
    if not _api().CredWriteW(ctypes.byref(k), 0):
        raise ctypes.WinError(ctypes.get_last_error())


def oku(ad=AD):
    if sys.platform != "win32":
        return None
    a, p = _api(), ctypes.POINTER(_Kimlik)()
    if not a.CredReadW(ad, 1, 0, ctypes.byref(p)):
        return None
    try:
        return ctypes.string_at(p.contents.CredentialBlob, p.contents.CredentialBlobSize).decode("utf-8")
    finally:
        a.CredFree(p)


def sil(ad=AD):
    if sys.platform == "win32":
        _api().CredDeleteW(ad, 1, 0)
