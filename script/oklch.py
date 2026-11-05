"""
oklch() как в CSS Color 4, возвращает pygame.Color (pygame-ce).

    oklch(0.7, 0.15, 30)            # как oklch(0.7 0.15 30)
    oklch("70%", 0.15, "30deg")     # как oklch(70% 0.15 30deg)
    oklch(0.7, "37.5%", 30, 0.5)    # как oklch(70% 37.5% 30 / 0.5)

Цвета вне sRGB приводятся к гамме алгоритмом из спецификации CSS
(уменьшение chroma с проверкой deltaEOK), а не грубым обрезанием.
Для простого обрезания передайте gamut_map=False.
"""

import math
import pygame

Number = float | int
Value = Number | str | None


# ---------- разбор аргументов в стиле CSS ----------

def _parse_lightness(v: Value) -> float:
    if v is None or v == "none":
        return 0.0
    if isinstance(v, str):
        v = v.strip()
        if v.endswith("%"):
            return float(v[:-1]) / 100.0          # 100% = 1.0
        return float(v)
    return float(v)


def _parse_chroma(v: Value) -> float:
    if v is None or v == "none":
        return 0.0
    if isinstance(v, str):
        v = v.strip()
        if v.endswith("%"):
            return float(v[:-1]) / 100.0 * 0.4    # 100% = 0.4
        return float(v)
    return float(v)


def _parse_hue(v: Value) -> float:
    if v is None or v == "none":
        return 0.0
    if isinstance(v, str):
        v = v.strip().lower()
        for unit, k in (("grad", 0.9), ("turn", 360.0),
                        ("rad", 180.0 / math.pi), ("deg", 1.0)):
            if v.endswith(unit):
                return float(v[: -len(unit)]) * k
        return float(v)
    return float(v)


def _parse_alpha(v: Value) -> float:
    if v is None or v == "none":
        return 1.0 if v is None else 0.0
    if isinstance(v, str):
        v = v.strip()
        if v.endswith("%"):
            return float(v[:-1]) / 100.0
        return float(v)
    return float(v)


# ---------- преобразования цветовых пространств ----------

def _oklab_to_linear_srgb(L, a, b):
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    return (
        +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    )


def _linear_srgb_to_oklab(r, g, b):
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (math.copysign(abs(x) ** (1 / 3), x) for x in (l, m, s))
    return (
        0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
        1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
        0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_,
    )


def _gamma(x):        # linear -> sRGB
    ax = abs(x)
    if ax <= 0.0031308:
        return 12.92 * x
    return math.copysign(1.055 * ax ** (1 / 2.4) - 0.055, x)


def _ungamma(x):      # sRGB -> linear
    ax = abs(x)
    if ax <= 0.04045:
        return x / 12.92
    return math.copysign(((ax + 0.055) / 1.055) ** 2.4, x)


def _oklch_to_srgb(L, C, H):
    h = math.radians(H)
    lin = _oklab_to_linear_srgb(L, C * math.cos(h), C * math.sin(h))
    return tuple(_gamma(x) for x in lin)


def _clip(rgb):
    return tuple(min(1.0, max(0.0, x)) for x in rgb)


def _in_gamut(rgb, eps=1e-6):
    return all(-eps <= x <= 1 + eps for x in rgb)


def _delta_eok(rgb, L, C, H):
    L2, a2, b2 = _linear_srgb_to_oklab(*(_ungamma(x) for x in rgb))
    h = math.radians(H)
    return math.dist((L, C * math.cos(h), C * math.sin(h)), (L2, a2, b2))


def _gamut_map(L, C, H):
    """CSS Color 4, §13.2 — binary search по chroma в OKLCH."""
    if L >= 1.0:
        return (1.0, 1.0, 1.0)
    if L <= 0.0:
        return (0.0, 0.0, 0.0)

    rgb = _oklch_to_srgb(L, C, H)
    if _in_gamut(rgb):
        return rgb

    JND, EPS = 0.02, 0.0001
    clipped = _clip(rgb)
    if _delta_eok(clipped, L, C, H) < JND:
        return clipped

    lo, hi, lo_in_gamut = 0.0, C, True
    while hi - lo > EPS:
        chroma = (lo + hi) / 2
        cur = _oklch_to_srgb(L, chroma, H)
        if lo_in_gamut and _in_gamut(cur):
            lo = chroma
            continue
        clipped = _clip(cur)
        e = _delta_eok(clipped, L, chroma, H)
        if e < JND:
            if JND - e < EPS:
                return clipped
            lo_in_gamut = False
            lo = chroma
        else:
            hi = chroma
    return clipped


# ---------- публичная функция ----------

def oklch(l: Value, c: Value, h: Value, alpha: Value = None,
          *, gamut_map: bool = True) -> pygame.Color:
    """Аналог CSS oklch(L C H / alpha), возвращает pygame.Color."""
    L = _parse_lightness(l)
    C = max(0.0, _parse_chroma(c))        # отрицательная chroma -> 0, как в CSS
    H = _parse_hue(h) % 360.0
    A = min(1.0, max(0.0, _parse_alpha(alpha)))
    L = min(1.0, max(0.0, L))             # CSS ограничивает L диапазоном [0, 1]

    if gamut_map:
        rgb = _gamut_map(L, C, H)
    else:
        rgb = _clip(_oklch_to_srgb(L, C, H))

    r, g, b = (round(min(1.0, max(0.0, x)) * 255) for x in rgb)
    return pygame.Color(r, g, b, round(A * 255))


def oklch_in_gamut(l: Value, c: Value, h: Value) -> bool:
    """True, если oklch(l c h) помещается в sRGB без приведения к гамме."""
    L = min(1.0, max(0.0, _parse_lightness(l)))
    C = max(0.0, _parse_chroma(c))
    H = _parse_hue(h) % 360.0
    return _in_gamut(_oklch_to_srgb(L, C, H))


if __name__ == "__main__":
    print(oklch(0.628, 0.2577, 29.23))      # ≈ red (255, 0, 0)
    print(oklch("86.64%", 0.2948, 142.5))   # ≈ lime (0, 255, 0)
    print(oklch(0.452, 0.313, 264.05))      # ≈ blue (0, 0, 255)
    print(oklch(0.7, 0.4, 150, "50%"))      # вне гаммы -> приведён к sRGB