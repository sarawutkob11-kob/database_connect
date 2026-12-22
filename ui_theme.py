"""Theme constants and pure image helpers (no tkinter, no app imports)."""

import math as _math
import struct as _struct
import zlib as _zlib

UI = {
    "bg": "#F8FAFC",
    "navy": "#1E293B",
    "card": "#FFFFFF",
    "border": "#E2E8F0",
    "border_strong": "#CBD5E1",
    "text": "#0F172A",
    "muted": "#64748B",
    "subtle": "#94A3B8",
    "surface": "#F8FAFC",
    "hover": "#F1F5F9",
    "primary": "#2563EB",
    "primary_hover": "#1D4ED8",
    "primary_disabled": "#BFDBFE",
    "primary_soft": "#EFF6FF",
    "success": "#16A34A",
    "success_hover": "#15803D",
    "success_soft": "#F0FDF4",
    "danger": "#DC2626",
    "danger_soft": "#FEF2F2",
    "danger_hover": "#FEE2E2",
    "ok": "#16A34A",
    "warn": "#D97706",
    "off": "#94A3B8",
}
UI_FONT = ("Segoe UI", 10)
UI_FONT_SM = ("Segoe UI", 9)

# Segoe MDL2 Assets glyphs (built into Windows 10/11)
PASSWORD_ICON_SHOW = ""  # eye
PASSWORD_ICON_HIDE = ""  # eye with slash
UI_FONT_SEMI = ("Segoe UI Semibold", 10)
UI_FONT_LABEL = ("Segoe UI Semibold", 9)
UI_FONT_TITLE = ("Segoe UI Semibold", 13)
UI_FONT_MONO = ("Consolas", 10)


def ui_button_style(kind="secondary", size="md"):
    """tk.Button option dict for the given visual kind."""
    pad = {"sm": (10, 3), "md": (14, 6), "lg": (22, 8)}[size]
    font = UI_FONT_SM if size == "sm" else UI_FONT
    base = dict(
        relief="flat",
        bd=0,
        highlightthickness=0,
        cursor="hand2",
        padx=pad[0],
        pady=pad[1],
        font=font,
    )
    if kind == "primary":
        base.update(
            bg=UI["primary"],
            fg="#FFFFFF",
            activebackground=UI["primary_hover"],
            activeforeground="#FFFFFF",
            disabledforeground="#EFF6FF",
            font=UI_FONT_LABEL if size == "sm" else UI_FONT_SEMI,
        )
    elif kind == "success":
        base.update(
            bg=UI["success"],
            fg="#FFFFFF",
            activebackground=UI["success_hover"],
            activeforeground="#FFFFFF",
            disabledforeground="#DCFCE7",
            font=UI_FONT_LABEL if size == "sm" else UI_FONT_SEMI,
        )
    elif kind == "danger":
        base.update(
            bg=UI["danger_soft"],
            fg=UI["danger"],
            activebackground=UI["danger_hover"],
            activeforeground=UI["danger"],
            disabledforeground=UI["subtle"],
        )
    else:  # secondary
        base.update(
            bg=UI["card"],
            fg=UI["text"],
            activebackground=UI["hover"],
            activeforeground=UI["text"],
            disabledforeground=UI["subtle"],
        )
    return base


_UI_HOVER = {
    "primary": ("primary", "primary_hover"),
    "success": ("success", "success_hover"),
    "danger": ("danger_soft", "danger_hover"),
    "secondary": ("card", "hover"),
}


DIALOG_TONES = {
    "warn": ("#FEF3C7", "#D97706", "⚠"),
    "danger": ("#FEE2E2", "#DC2626", "✕"),
    "info": ("#DBEAFE", "#2563EB", "i"),
    "brand": ("#DBEAFE", "#2563EB", "▣"),
}


def _rgb(hex_color):
    c = hex_color.lstrip("#")
    return tuple(int(c[i : i + 2], 16) for i in (0, 2, 4))


def _png_rgba(w, h, rows):
    raw = b"".join(b"\x00" + bytes(r) for r in rows)

    def chunk(kind, data):
        return (
            _struct.pack(">I", len(data))
            + kind
            + data
            + _struct.pack(">I", _zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", _struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", _zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def _sdf_round_rect(px, py, w, h, r, inset=0.0):
    hw, hh, rr = w / 2 - inset, h / 2 - inset, max(r - inset, 0.0)
    qx, qy = abs(px - w / 2) - (hw - rr), abs(py - h / 2) - (hh - rr)
    return _math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - rr


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return _math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _image_rows(w, h, r, fill, border, bw, stroke, stroke_color, stroke_w, underline):
    f = _rgb(fill) if fill else None
    b = _rgb(border) if border else None
    s = _rgb(stroke_color) if stroke_color else None
    u = _rgb(underline) if underline else None
    rows = []
    for y in range(h):
        row = []
        for x in range(w):
            px, py = x + 0.5, y + 0.5
            layers = []  # (colour, coverage) painted bottom → top
            if f or b:
                outer = min(max(0.5 - _sdf_round_rect(px, py, w, h, r), 0.0), 1.0)
                inner = (
                    min(max(0.5 - _sdf_round_rect(px, py, w, h, r, bw), 0.0), 1.0) if b else outer
                )
                if f:
                    layers.append((f, inner))
                if b:
                    layers.append((b, max(outer - inner, 0.0)))
            if u and y >= h - 2:
                layers.append((u, 1.0))
            if s and stroke:
                d = min(
                    _seg_dist(px, py, *stroke[i], *stroke[i + 1]) for i in range(len(stroke) - 1)
                )
                layers.append((s, min(max(stroke_w / 2 + 0.5 - d, 0.0), 1.0)))
            a, col = 0.0, [0.0, 0.0, 0.0]
            for c, cov in layers:  # "over" compositing
                if cov <= 0:
                    continue
                na = cov + a * (1 - cov)
                col = [(c[i] * cov + col[i] * a * (1 - cov)) / na for i in range(3)]
                a = na
            row += [int(round(v)) for v in col] + [int(round(255 * a))]
        rows.append(row)
    return rows
