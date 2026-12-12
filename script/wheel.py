"""
Цветовое колесо OKLCH на pygame-ce.

- Кольцо OKLCH нарисовано один раз в Surface, этот Surface служит фоном.
- 6 кружков на кольце задают hue. Кружок двигается мышью, а цвет
  обновляется по MOUSEBUTTONUP.
- Главный кружок (с линией 3px) двигает за собой все остальные.
- Ползунки слева (L) и справа (C) задают значения в процентах.

Требуется файл oklch.py рядом.
"""

import math
import pygame
from oklch import oklch, oklch_in_gamut

W, H = 900, 600
CX, CY = W // 2, H // 2
RING_R = 220          # радиус кольца
RING_W = 8            # толщина кольца, px
KNOB_R = 18           # радиус кружков
MAIN = 0              # индекс главного кружка

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GRAY = (90, 90, 90)


# ---------- геометрия ----------

def hue_to_pos(h):
    a = math.radians(h)
    return CX + RING_R * math.cos(a), CY - RING_R * math.sin(a)


def pos_to_hue(x, y):
    return math.degrees(math.atan2(CY - y, x - CX)) % 360


def hue_color(h, L, C):
    return oklch(f"{L}%", f"{C}%", h)


# ---------- фон с кольцом ----------

def render_ring(L, C):
    surf = pygame.Surface((W, H))
    surf.fill(BLACK)
    r0 = RING_R - RING_W / 2
    r1 = RING_R + RING_W / 2
    for deg in range(360):
        if not oklch_in_gamut(f"{L}%", f"{C}%", deg):
            continue
        color = hue_color(deg, L, C)
        # сектор чуть шире 1° — без щелей между соседями
        a0 = math.radians(deg - 0.6)
        a1 = math.radians(deg + 0.6)
        pts = [
            (CX + r0 * math.cos(a0), CY - r0 * math.sin(a0)),
            (CX + r1 * math.cos(a0), CY - r1 * math.sin(a0)),
            (CX + r1 * math.cos(a1), CY - r1 * math.sin(a1)),
            (CX + r0 * math.cos(a1), CY - r0 * math.sin(a1)),
        ]
        pygame.draw.polygon(surf, color, pts)
    draw_gray_palette(surf)
    return surf


# ---------- ч/б палитра слева: oklch(L 0 0), шаг 5% ----------

def draw_gray_palette(surf):
    font = pygame.font.Font(None, 16)
    steps = list(range(0, 101, 5))           # 21 оттенок
    x, w = 10, 50
    top, bottom = 20, H - 20
    sh = (bottom - top) / len(steps)
    for i, L in enumerate(reversed(steps)):  # светлый сверху
        rect = pygame.Rect(x, round(top + i * sh), w, round(sh) + 1)
        pygame.draw.rect(surf, oklch(f"{L}%", 0, 0), rect)
        label = font.render(f"{L}%", True, BLACK if L > 60 else WHITE)
        surf.blit(label, label.get_rect(center=rect.center))


# ---------- ползунок ----------

class Slider:
    def __init__(self, x, top, bottom, value, label):
        self.x, self.top, self.bottom = x, top, bottom
        self.value = value          # 0..100 (%)
        self.label = label

    def knob_y(self):
        return self.bottom - (self.bottom - self.top) * self.value / 100

    def hit(self, pos):
        x, y = pos
        return abs(x - self.x) <= 15 and self.top - 15 <= y <= self.bottom + 15

    def set_from_y(self, y):
        t = (self.bottom - y) / (self.bottom - self.top)
        self.value = round(max(0.0, min(1.0, t)) * 100)

    def draw(self, screen, font):
        pygame.draw.line(screen, GRAY, (self.x, self.top), (self.x, self.bottom), 4)
        ky = self.knob_y()
        pygame.draw.circle(screen, WHITE, (self.x, ky), 10)
        text = font.render(f"{self.label} {self.value}%", True, WHITE)
        screen.blit(text, text.get_rect(center=(self.x, self.bottom + 30)))


# ---------- приложение ----------

def main():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("OKLCH wheel")
    clock = pygame.time.Clock()
    font = pygame.font.Font(None, 22)
    knob_font = pygame.font.Font(None, 18)

    slider_L = Slider(130, 100, 480, 70, "L")
    slider_C = Slider(W - 80, 100, 480, 40, "C")

    hues = [i * 60.0 for i in range(6)]

    def recolor():
        L, C = slider_L.value, slider_C.value
        colors = [hue_color(h, L, C) for h in hues]
        outside = [not oklch_in_gamut(f"{L}%", f"{C}%", h) for h in hues]
        return colors, outside

    background = render_ring(slider_L.value, slider_C.value)
    colors, outside = recolor()

    drag = None           # ("knob", index, offset) | ("slider", slider)
    toast_until = 0       # до какого момента показывать «Скопировано»

    running = True
    while running:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False

            elif e.type == pygame.KEYDOWN and e.key == pygame.K_c:
                L, C = slider_L.value, slider_C.value
                text = "\n".join(
                    f"oklch({L}% {C}% {round(h) % 360})" for h in hues
                )
                pygame.scrap.put_text(text)
                toast_until = pygame.time.get_ticks() + 1500

            elif e.type == pygame.KEYDOWN and e.key == pygame.K_h:
                L, C = slider_L.value, slider_C.value
                text = "\n".join(
                    "#{:02x}{:02x}{:02x}".format(*hue_color(h, L, C)[:3])
                    for h in hues
                )
                pygame.scrap.put_text(text)
                toast_until = pygame.time.get_ticks() + 1500

            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                # главный проверяем первым — он рисуется поверх
                order = [MAIN] + [i for i in range(len(hues)) if i != MAIN]
                for i in order:
                    kx, ky = hue_to_pos(hues[i])
                    if math.hypot(e.pos[0] - kx, e.pos[1] - ky) <= KNOB_R:
                        offset = hues[i] - pos_to_hue(*e.pos)
                        drag = ("knob", i, offset)
                        break
                else:
                    for s in (slider_L, slider_C):
                        if s.hit(e.pos):
                            drag = ("slider", s)
                            s.set_from_y(e.pos[1])
                            break

            elif e.type == pygame.MOUSEMOTION and drag:
                if drag[0] == "knob":
                    _, i, offset = drag
                    new_h = (pos_to_hue(*e.pos) + offset) % 360
                    if i == MAIN:
                        delta = new_h - hues[MAIN]
                        hues = [(h + delta) % 360 for h in hues]
                    else:
                        hues[i] = new_h
                else:
                    drag[1].set_from_y(e.pos[1])

            elif e.type == pygame.MOUSEBUTTONUP and e.button == 1 and drag:
                if drag[0] == "slider":
                    background = render_ring(slider_L.value, slider_C.value)
                colors, outside = recolor()
                drag = None

        # ---------- отрисовка ----------
        screen.blit(background, (0, 0))

        for i, h in enumerate(hues):
            if i != MAIN:
                pygame.draw.aaline(screen, WHITE, (CX, CY), hue_to_pos(h))
        pygame.draw.line(screen, WHITE, (CX, CY), hue_to_pos(hues[MAIN]), 3)

        text_color = BLACK if slider_L.value > 60 else WHITE
        for i in [j for j in range(len(hues)) if j != MAIN] + [MAIN]:
            pos = hue_to_pos(hues[i])
            pygame.draw.circle(screen, colors[i], pos, KNOB_R)
            if outside[i]:      # цвет вне sRGB — красная обводка
                pygame.draw.circle(screen, (255, 0, 0), pos, KNOB_R, 2)
            label = knob_font.render(f"{round(hues[i]) % 360}°", True, text_color)
            screen.blit(label, label.get_rect(center=pos))

        pygame.draw.circle(screen, WHITE, (CX, CY), 4)

        slider_L.draw(screen, font)
        slider_C.draw(screen, font)

        if pygame.time.get_ticks() < toast_until:
            msg = font.render("Скопировано в буфер", True, WHITE)
            screen.blit(msg, msg.get_rect(center=(CX, H - 25)))

        pygame.display.flip()
        clock.tick(60)

    pygame.quit()


if __name__ == "__main__":
    main()