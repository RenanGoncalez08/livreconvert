"""Cromo nativo da janela no Windows 11: modo escuro, cores da barra de título e cantos.

Tudo é opcional. Fora do Windows, ou quando o sistema não suporta um atributo (Windows 10,
por exemplo), as funções não fazem nada, não levantam exceção e devolvem False ou True
conforme o padrão descrito em cada função.
"""

from __future__ import annotations

import ctypes
import re
import sys

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWCP_ROUND = 2

SPI_GETCLIENTAREAANIMATION = 0x1042

_HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")

# Falhas esperadas ao carregar DLLs ou chamar a API (fora do Windows, DLL ausente, assinatura).
_CALL_ERRORS = (OSError, AttributeError, TypeError, ValueError, ctypes.ArgumentError)


def colorref(hex: str) -> int:
    """Converte "#RRGGBB" para COLORREF (0x00BBGGRR). Hex inválido levanta ValueError."""
    if not isinstance(hex, str) or _HEX_COLOR.fullmatch(hex) is None:
        raise ValueError(f"cor inválida, esperado '#RRGGBB': {hex!r}")
    red = int(hex[1:3], 16)
    green = int(hex[3:5], 16)
    blue = int(hex[5:7], 16)
    return (blue << 16) | (green << 8) | red


def _get_dwmapi():
    """Carrega dwmapi.dll (só chamada no Windows) e declara a assinatura usada."""
    dwmapi = ctypes.WinDLL("dwmapi")
    func = dwmapi.DwmSetWindowAttribute
    func.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
    func.restype = ctypes.c_long
    return dwmapi


def _get_user32():
    """Carrega user32.dll (só chamada no Windows) e declara a assinatura usada."""
    user32 = ctypes.WinDLL("user32")
    func = user32.SystemParametersInfoW
    func.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
    func.restype = ctypes.c_int
    return user32


def _set_attribute(dwmapi, hwnd: int, attribute: int, value: ctypes.c_int | ctypes.c_uint) -> bool:
    """Chama DwmSetWindowAttribute. True se o HRESULT for S_OK; nunca levanta."""
    try:
        hresult = dwmapi.DwmSetWindowAttribute(
            hwnd, attribute, ctypes.pointer(value), ctypes.sizeof(value)
        )
    except _CALL_ERRORS:
        return False
    return hresult == 0


def apply_window_chrome(hwnd: int, *, dark: bool, caption: str, border: str) -> bool:
    """Aplica modo escuro, cor da barra de título, cor da borda e cantos arredondados.

    `caption` e `border` são cores "#RRGGBB". Cor inválida só pula o atributo dela.
    Retorna True se ao menos o modo escuro foi aplicado. Fora do Windows, retorna False
    sem importar nada do Windows. Nunca levanta exceção.
    """
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        dwmapi = _get_dwmapi()
    except _CALL_ERRORS:
        return False

    try:
        applied = _set_attribute(
            dwmapi, hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.c_int(1 if dark else 0)
        )
        _set_attribute(dwmapi, hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.c_int(DWMWCP_ROUND))
        for attribute, color in (
            (DWMWA_BORDER_COLOR, border),
            (DWMWA_CAPTION_COLOR, caption),
        ):
            try:
                value = ctypes.c_uint(colorref(color))
            except ValueError:
                continue
            _set_attribute(dwmapi, hwnd, attribute, value)
        return applied
    except _CALL_ERRORS:
        return False


def animations_enabled() -> bool:
    """Diz se o Windows tem "Efeitos de animação" ligados (SPI_GETCLIENTAREAANIMATION).

    Fora do Windows, ou se a consulta falhar, retorna True.
    """
    if sys.platform != "win32":
        return True
    try:
        user32 = _get_user32()
        flag = ctypes.c_int(1)
        ok = user32.SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, ctypes.pointer(flag), 0)
        if not ok:
            return True
        return bool(flag.value)
    except _CALL_ERRORS:
        return True
