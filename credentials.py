"""DPAPI текущего пользователя Windows."""

import ctypes as c
from ctypes import wintypes as w
from settings import LOCAL
from updater import Problem

file = LOCAL / "github.dpapi"


class Blob(c.Structure):
    _fields_ = [("size", w.DWORD), ("data", c.c_void_p)]


def transform(data, encrypt):
    buf = c.create_string_buffer(data)
    source = Blob(len(data), c.addressof(buf))
    out = Blob()
    fn = (
        c.windll.crypt32.CryptProtectData
        if encrypt
        else c.windll.crypt32.CryptUnprotectData
    )
    if not fn(c.byref(source), None, None, None, None, 1, c.byref(out)):
        raise Problem("Ошибка защиты данных Windows. Подключите GitHub повторно.")
    try:
        return c.string_at(out.data, out.size)
    finally:
        c.windll.kernel32.LocalFree(c.c_void_p(out.data))


def read():
    return transform(file.read_bytes(), False).decode() if file.exists() else None


def save(token):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(transform(token.encode(), True))


def disconnect():
    file.unlink(missing_ok=True)
