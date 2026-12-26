#!/usr/bin/env python3
"""fx_lab.py — Prototype workbench for Kettle TUI pixel graphic effects.

Uses Textual + Rich half-block canvas rendering (▀, U+2580):
- Each terminal cell contains 2 vertical subpixels (1:1 visual square pixels).
- Foreground RGB = top subpixel; Background RGB = bottom subpixel.
- Direct render_line() segment generation for minimal CPU overhead.

Run with:
    .venv/bin/python tools/fx_lab.py
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass
from typing import List, Tuple

from rich.color import Color
from rich.segment import Segment
from rich.style import Style
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Vertical
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import Footer, Header, Static

# ── Kettle Dark & Glaze Palettes ─────────────────────────────────────────────
# Ground and surface tones from the kettle-dark palette
COLOR_GROUND = (0x16, 0x16, 0x1E)   # #16161e
COLOR_WELL   = (0x10, 0x10, 0x17)   # #101017
COLOR_ACTIVE = (0x22, 0x22, 0x2B)   # #22222b
COLOR_INK    = (0xD8, 0xD8, 0xE0)   # #d8d8e0
COLOR_MUTED  = (0x8A, 0x8A, 0x92)   # #8a8a92

# Enamel glaze accents from kettle-glazes
GLAZE_PACKS = {
    "cerise":    {"name": "Cerise",    "primary": (0xD4, 0x4B, 0x56), "glow": (0xF4, 0x8E, 0x97)},
    "nectar":    {"name": "Nectar",    "primary": (0xC8, 0xA2, 0x4A), "glow": (0xF2, 0xD0, 0x7E)},
    "artichaut": {"name": "Artichaut", "primary": (0x7D, 0xBA, 0x6F), "glow": (0xA8, 0xDE, 0x9D)},
    "marseille": {"name": "Marseille", "primary": (0x5E, 0x92, 0xC6), "glow": (0x96, 0xBD, 0xE4)},
    "cobalt":    {"name": "Cobalt",    "primary": (0x46, 0x6E, 0xB0), "glow": (0x7E, 0xA0, 0xD6)},
    "graphite":  {"name": "Graphite",  "primary": (0x80, 0x88, 0x98), "glow": (0xB0, 0xB8, 0xC6)},
}


# ── Pixel Buffer (Half-Block Canvas Primitive) ───────────────────────────────

class PixelBuffer:
    """2D RGB pixel buffer with alpha blending and half-block generation."""

    def __init__(self, width: int, height: int, bg_color: Tuple[int, int, int] = COLOR_GROUND):
        self.width = max(1, width)
        self.height = max(1, height)
        self.bg_color = bg_color
        self.pixels: List[Tuple[int, int, int]] = [bg_color] * (self.width * self.height)

    def clear(self) -> None:
        bg = self.bg_color
        self.pixels = [bg] * (self.width * self.height)

    def set_pixel(self, x: int, y: int, r: int, g: int, b: int) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            self.pixels[y * self.width + x] = (
                max(0, min(255, r)),
                max(0, min(255, g)),
                max(0, min(255, b)),
            )

    def blend_pixel(self, x: int, y: int, r: int, g: int, b: int, alpha: float) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            if alpha <= 0.0:
                return
            if alpha >= 1.0:
                self.set_pixel(x, y, r, g, b)
                return
            idx = y * self.width + x
            cur = self.pixels[idx]
            inv = 1.0 - alpha
            nr = int(cur[0] * inv + r * alpha)
            ng = int(cur[1] * inv + g * alpha)
            nb = int(cur[2] * inv + b * alpha)
            self.pixels[idx] = (nr, ng, nb)

    def fade(self, factor: float) -> None:
        """Fade all pixels exponentially toward bg_color."""
        bg = self.bg_color
        bgr, bgg, bgb = bg
        inv = 1.0 - factor
        for i, (r, g, b) in enumerate(self.pixels):
            if (r, g, b) != bg:
                nr = int(r * factor + bgr * inv)
                ng = int(g * factor + bgg * inv)
                nb = int(b * factor + bgb * inv)
                self.pixels[i] = (nr, ng, nb)

    def get_pixel(self, x: int, y: int) -> Tuple[int, int, int]:
        if 0 <= x < self.width and 0 <= y < self.height:
            return self.pixels[y * self.width + x]
        return self.bg_color


# ── Procedural Effects ────────────────────────────────────────────────────────

@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    size: float


class SteamEffect:
    """Turbulent steam plume emitter simulating convective buoyancy."""

    def __init__(self):
        self.particles: List[Particle] = []
        self.time = 0.0
        self.intensity = 1.0

    def tick(self, dt: float, width: int, height: int) -> None:
        self.time += dt

        # Spawn new steam particles near the lower center
        spawn_count = int(3 * self.intensity)
        cx = width / 2.0
        base_y = height - 2.0

        for _ in range(spawn_count):
            jitter_x = (random.random() - 0.5) * (width * 0.25)
            vx = (random.random() - 0.5) * 0.8
            vy = -(random.random() * 1.8 + 1.2) * self.intensity
            max_life = random.random() * 2.5 + 1.5
            self.particles.append(Particle(
                x=cx + jitter_x,
                y=base_y,
                vx=vx,
                vy=vy,
                life=max_life,
                max_life=max_life,
                size=random.random() * 1.5 + 0.8,
            ))

        # Update living particles with sine wave turbulence
        survivors = []
        for p in self.particles:
            p.life -= dt
            if p.life <= 0:
                continue

            # Convection eddy wobble
            freq = 2.5
            wobble = math.sin(p.y * 0.2 + self.time * freq) * 0.7
            p.x += (p.vx + wobble) * dt * 8.0
            p.y += p.vy * dt * 8.0

            if 0 <= p.x < width and 0 <= p.y < height:
                survivors.append(p)
        self.particles = survivors

    def draw(self, buffer: PixelBuffer, glaze: dict) -> None:
        buffer.fade(0.88)
        primary = glaze["primary"]
        glow = glaze["glow"]

        for p in self.particles:
            age = 1.0 - (p.life / p.max_life)
            alpha = math.sin(age * math.pi) * 0.85

            # Early steam has subtle glaze warmth; mature steam turns cool vapor white
            mix = min(1.0, age * 1.5)
            r = int(primary[0] * (1.0 - mix) + 0xEE * mix)
            g = int(primary[1] * (1.0 - mix) + 0xEE * mix)
            b = int(primary[2] * (1.0 - mix) + 0xF5 * mix)

            px = int(round(p.x))
            py = int(round(p.y))
            buffer.blend_pixel(px, py, r, g, b, alpha)
            # Soft particle halo
            buffer.blend_pixel(px + 1, py, r, g, b, alpha * 0.35)
            buffer.blend_pixel(px - 1, py, r, g, b, alpha * 0.35)
            buffer.blend_pixel(px, py + 1, r, g, b, alpha * 0.35)


class HeatGlowEffect:
    """Cellular bottom-row heat conduction element (kettle heating base)."""

    def __init__(self):
        self.heat_grid: List[float] = []
        self.w = 0
        self.h = 0
        self.intensity = 1.0

    def tick(self, dt: float, width: int, height: int) -> None:
        if self.w != width or self.h != height:
            self.w, self.h = width, height
            self.heat_grid = [0.0] * (width * height)

        # Seed random heat bursts along the bottom row
        bottom_y = height - 1
        for x in range(width):
            if random.random() < 0.35 * self.intensity:
                self.heat_grid[bottom_y * width + x] = min(1.0, random.random() * 0.9 + 0.3)

        # Convective upward decay
        new_grid = list(self.heat_grid)
        for y in range(height - 1):
            for x in range(width):
                idx = y * width + x
                below_idx = (y + 1) * width + x
                left_idx = (y + 1) * width + max(0, x - 1)
                right_idx = (y + 1) * width + min(width - 1, x + 1)

                convection = (
                    self.heat_grid[below_idx] * 0.55 +
                    self.heat_grid[left_idx] * 0.22 +
                    self.heat_grid[right_idx] * 0.22
                )
                decay = 0.82
                new_grid[idx] = convection * decay

        self.heat_grid = new_grid

    def draw(self, buffer: PixelBuffer, glaze: dict) -> None:
        primary = glaze["primary"]
        glow = glaze["glow"]
        bg = buffer.bg_color

        for y in range(self.h):
            for x in range(self.w):
                h = self.heat_grid[y * self.w + x]
                if h < 0.05:
                    buffer.set_pixel(x, y, bg[0], bg[1], bg[2])
                elif h < 0.45:
                    t = h / 0.45
                    r = int(bg[0] + (primary[0] - bg[0]) * t)
                    g = int(bg[1] + (primary[1] - bg[1]) * t)
                    b = int(bg[2] + (primary[2] - bg[2]) * t)
                    buffer.set_pixel(x, y, r, g, b)
                else:
                    t = (h - 0.45) / 0.55
                    r = int(primary[0] + (glow[0] - primary[0]) * t)
                    g = int(primary[1] + (glow[1] - primary[1]) * t)
                    b = int(primary[2] + (glow[2] - primary[2]) * t)
                    buffer.set_pixel(x, y, r, g, b)


class KettleSpriteEffect:
    """Low-res pixel art kettle with enamel lid knob and intermittent steam puff."""

    # 16x12 pixel art kettle silhouette:
    # '.' = empty, 'B' = kettle body (slate), 'K' = enamel lid knob, 'H' = handle, 'S' = spout
    SPRITE = [
        "......KK........",
        ".....BBBB.......",
        "....BBBBBB..HH..",
        "...BBBBBBBB..H..",
        ".S.BBBBBBBB..H..",
        "SS.BBBBBBBB..H..",
        ".S.BBBBBBBB..H..",
        "...BBBBBBBB..H..",
        "....BBBBBB..HH..",
        ".....BBBB.......",
        "....BBBBBB......",
        "...BBBBBBBB.....",
    ]

    def __init__(self):
        self.time = 0.0
        self.particles: List[Particle] = []

    def tick(self, dt: float, width: int, height: int) -> None:
        self.time += dt

        # Spout tip is approximately at (ox + 1, oy + 4)
        sw = len(self.SPRITE[0])
        sh = len(self.SPRITE)
        ox = max(2, (width - sw) // 2)
        oy = max(2, (height - sh) // 2 + 3)
        spout_x = ox + 1.0
        spout_y = oy + 4.5

        # Puff periodic steam
        if random.random() < 0.4:
            vx = -(random.random() * 1.2 + 0.6)
            vy = -(random.random() * 0.8 + 0.6)
            life = random.random() * 1.5 + 1.0
            self.particles.append(Particle(
                x=spout_x,
                y=spout_y,
                vx=vx,
                vy=vy,
                life=life,
                max_life=life,
                size=1.0,
            ))

        survivors = []
        for p in self.particles:
            p.life -= dt
            if p.life <= 0:
                continue
            p.x += p.vx * dt * 6.0
            p.y += p.vy * dt * 6.0
            if 0 <= p.x < width and 0 <= p.y < height:
                survivors.append(p)
        self.particles = survivors

    def draw(self, buffer: PixelBuffer, glaze: dict) -> None:
        buffer.clear()
        sw = len(self.SPRITE[0])
        sh = len(self.SPRITE)
        ox = (buffer.width - sw) // 2
        oy = (buffer.height - sh) // 2 + 3

        knob_color = glaze["glow"]
        body_color = (0x45, 0x47, 0x5A)
        handle_color = (0x31, 0x32, 0x44)

        for sy, row in enumerate(self.SPRITE):
            for sx, ch in enumerate(row):
                px = ox + sx
                py = oy + sy
                if ch == 'K':
                    buffer.set_pixel(px, py, *knob_color)
                elif ch in ('B', 'S'):
                    buffer.set_pixel(px, py, *body_color)
                elif ch == 'H':
                    buffer.set_pixel(px, py, *handle_color)

        # Draw steam puffs
        for p in self.particles:
            age = 1.0 - (p.life / p.max_life)
            alpha = (1.0 - age) * 0.75
            buffer.blend_pixel(int(p.x), int(p.y), 0xDD, 0xDD, 0xEE, alpha)


# ── Textual Widget: Pixel Canvas ─────────────────────────────────────────────

class KettlePixelCanvas(Widget):
    """Textual widget that renders a PixelBuffer via render_line using half-blocks."""

    DEFAULT_CSS = """
    KettlePixelCanvas {
        width: 100%;
        height: 100%;
        min-height: 8;
        background: #16161e;
    }
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.buffer = PixelBuffer(1, 1, COLOR_GROUND)
        self.effects = [
            ("Steam Plume (Agent Busy)", SteamEffect()),
            ("Heat Glow (Base Element)", HeatGlowEffect()),
            ("Kettle Mascot (Sprite)", KettleSpriteEffect()),
        ]
        self.effect_index = 0
        self.glaze_keys = list(GLAZE_PACKS.keys())
        self.glaze_index = 0
        self.is_paused = False
        self.last_tick = time.time()
        self.fps = 25
        self.measured_fps = 0.0
        self._frame_count = 0
        self._fps_timer = time.time()

    def on_mount(self) -> None:
        self.set_interval(1.0 / self.fps, self._step)

    def _sync_buffer_size(self) -> None:
        cols = max(4, self.size.width)
        rows = max(4, self.size.height)
        px_w = cols
        px_h = rows * 2  # 2 subpixels per terminal cell

        if self.buffer.width != px_w or self.buffer.height != px_h:
            self.buffer = PixelBuffer(px_w, px_h, COLOR_GROUND)

    def _step(self) -> None:
        now = time.time()
        dt = now - self.last_tick
        self.last_tick = now

        # Update FPS calculation
        self._frame_count += 1
        if now - self._fps_timer >= 1.0:
            self.measured_fps = self._frame_count / (now - self._fps_timer)
            self._frame_count = 0
            self._fps_timer = now

        if self.is_paused:
            return

        self._sync_buffer_size()
        _, effect = self.effects[self.effect_index]
        glaze = GLAZE_PACKS[self.glaze_keys[self.glaze_index]]

        effect.tick(dt, self.buffer.width, self.buffer.height)
        effect.draw(self.buffer, glaze)
        self.refresh()

    def render_line(self, y: int) -> Strip:
        """Render one terminal row = 2 subpixel rows using '▀'."""
        if y * 2 + 1 >= self.buffer.height:
            return Strip.blank(self.size.width)

        top_y = y * 2
        bot_y = y * 2 + 1
        segments: List[Segment] = []

        for x in range(min(self.size.width, self.buffer.width)):
            top_rgb = self.buffer.get_pixel(x, top_y)
            bot_rgb = self.buffer.get_pixel(x, bot_y)

            style = Style(
                color=Color.from_rgb(*top_rgb),
                bgcolor=Color.from_rgb(*bot_rgb),
            )
            segments.append(Segment("▀", style))

        return Strip(segments, len(segments))

    def next_effect(self) -> str:
        self.effect_index = (self.effect_index + 1) % len(self.effects)
        self.buffer.clear()
        return self.effects[self.effect_index][0]

    def set_effect(self, index: int) -> str:
        self.effect_index = index % len(self.effects)
        self.buffer.clear()
        return self.effects[self.effect_index][0]

    def cycle_glaze(self) -> str:
        self.glaze_index = (self.glaze_index + 1) % len(self.glaze_keys)
        return GLAZE_PACKS[self.glaze_keys[self.glaze_index]]["name"]

    def toggle_pause(self) -> bool:
        self.is_paused = not self.is_paused
        return self.is_paused


# ── Textual Application ───────────────────────────────────────────────────────

class FxLabApp(App[None]):
    """Interactive playground for prototyping Kettle TUI pixel effects."""

    TITLE = "Kettle FX Lab"
    SUB_TITLE = "Pixel Graphic Workbench"

    BINDINGS = [
        Binding("1", "effect_1", "1 Steam", show=True),
        Binding("2", "effect_2", "2 Heat", show=True),
        Binding("3", "effect_3", "3 Mascot", show=True),
        Binding("p", "cycle_glaze", "p Glaze", show=True),
        Binding("space", "toggle_pause", "Space Pause", show=True),
        Binding("q", "quit", "q Quit", show=True),
    ]

    CSS = """
    Screen {
        background: #101017;
        color: #d8d8e0;
    }
    #meta-bar {
        dock: top;
        height: 1;
        background: #16161e;
        color: #8a8a92;
        padding: 0 1;
    }
    #canvas-container {
        width: 100%;
        height: 1fr;
        background: #16161e;
        border: solid #22222b;
    }
    """

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(id="meta-bar")
        with Container(id="canvas-container"):
            yield KettlePixelCanvas(id="canvas")
        yield Footer()

    def on_mount(self) -> None:
        self.update_meta_bar()
        self.set_interval(0.5, self.update_meta_bar)

    def update_meta_bar(self) -> None:
        canvas = self.query_one(KettlePixelCanvas)
        effect_name, _ = canvas.effects[canvas.effect_index]
        glaze_name = GLAZE_PACKS[canvas.glaze_keys[canvas.glaze_index]]["name"]
        status = "PAUSED" if canvas.is_paused else f"{canvas.measured_fps:4.1f} FPS"
        res = f"{canvas.buffer.width}x{canvas.buffer.height}px"
        text = f"Effect: [bold]{effect_name}[/]  ·  Glaze: [cyan]{glaze_name}[/]  ·  Canvas: {res}  ·  {status}"
        self.query_one("#meta-bar", Static).update(text)

    def action_effect_1(self) -> None:
        self.query_one(KettlePixelCanvas).set_effect(0)
        self.update_meta_bar()

    def action_effect_2(self) -> None:
        self.query_one(KettlePixelCanvas).set_effect(1)
        self.update_meta_bar()

    def action_effect_3(self) -> None:
        self.query_one(KettlePixelCanvas).set_effect(2)
        self.update_meta_bar()

    def action_cycle_glaze(self) -> None:
        self.query_one(KettlePixelCanvas).cycle_glaze()
        self.update_meta_bar()

    def action_toggle_pause(self) -> None:
        self.query_one(KettlePixelCanvas).toggle_pause()
        self.update_meta_bar()


def main():
    app = FxLabApp()
    app.run()


if __name__ == "__main__":
    main()
