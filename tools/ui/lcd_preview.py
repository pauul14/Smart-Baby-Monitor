"""HOST PREVIEW of the RT-Spark LCD layout (src/app/task_ui.c) - NOT device evidence.

Re-implements the same drawing calls (fill_rect, 5x7 font from src/drivers/font5x7.c scaled in 6x8 cells,
rounded spans, text fields padded/truncated to `cols`) with sample data, so the layout and text fit can
be reviewed before the board is available. Any difference from the firmware is a preview bug; the real
evidence is a photo of the panel during an approved session.

Usage: .venv\\Scripts\\python tools\\ui\\lcd_preview.py  ->  evidence/offline/ui_preview/lcd_*.png + fit report
"""
from __future__ import annotations

import json
import pathlib
import re

from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "evidence" / "offline" / "ui_preview"


def rgb(c565: int) -> tuple[int, int, int]:
    return (((c565 >> 11) & 31) * 255 // 31, ((c565 >> 5) & 63) * 255 // 63, (c565 & 31) * 255 // 31)


SRC = (ROOT / "src" / "app" / "task_ui.c").read_text(encoding="utf-8")
PAL = {m.group(1): int(m.group(2), 16) for m in re.finditer(r"#define (UI_\w+)\s+0x([0-9A-Fa-f]+)u", SRC)}
GEO = {m.group(1): m.group(2) for m in re.finditer(r"#define (CARD_X|CARD_W|ST_Y|ST_H|CT_Y|CT_H|ROW_H|VAL_X|VAL_COLS)\s+(\d+)", SRC)}
G = {k: int(v) for k, v in GEO.items()}
G["ROW_Y0"] = G["CT_Y"] + 22
FONT_SRC = (ROOT / "src" / "drivers" / "font5x7.c").read_text(encoding="utf-8")
FONT = [[int(b, 16) for b in g.split(",")] for g in re.findall(r"\{(0x[0-9A-Fa-f]{2}(?:,0x[0-9A-Fa-f]{2}){4})\}", FONT_SRC)]


class Panel:
    def __init__(self):
        self.img = Image.new("RGB", (240, 240))
        self.d = ImageDraw.Draw(self.img)
        self.fits: list[dict] = []

    def fill(self, x, y, w, h, c):
        if w > 0 and h > 0:
            self.d.rectangle([x, y, x + w - 1, y + h - 1], fill=rgb(c))

    def round(self, x, y, w, h, r, c):
        import math
        for i in range(r):
            dy = 2 * (r - i) - 1
            half = math.isqrt(4 * r * r - dy * dy) // 2
            inset = r - half
            self.fill(x + inset, y + i, w - 2 * inset, 1, c)
            self.fill(x + inset, y + h - 1 - i, w - 2 * inset, 1, c)
        self.fill(x, y + r, w, h - 2 * r, c)

    def char(self, x, y, ch, s, fg, bg):
        self.fill(x, y, 6 * s, 8 * s, bg)
        o = ord(ch) - 0x20
        g = FONT[o] if 0 <= o < len(FONT) else FONT[0]
        for cx in range(5):
            for cy in range(7):
                if g[cx] >> cy & 1:
                    self.fill(x + cx * s, y + cy * s, s, s, fg)

    def text(self, x, y, t, s, fg, bg, name=""):
        for i, ch in enumerate(t):
            self.char(x + i * 6 * s, y, ch, s, fg, bg)
        self.fits.append({"name": name or t, "x0": x, "x1": x + len(t) * 6 * s, "y1": y + 8 * s, "ok": x + len(t) * 6 * s <= 240})

    def field(self, x, y, t, cols, s, fg, bg, name=""):
        shown = t[:cols]
        for i, ch in enumerate(shown):
            self.char(x + i * 6 * s, y, ch, s, fg, bg)
        self.fill(x + len(shown) * 6 * s, y, (cols - len(shown)) * 6 * s, 8 * s, bg)
        self.fits.append({"name": name or t, "x0": x, "x1": x + cols * 6 * s, "y1": y + 8 * s,
                          "truncated": len(t) > cols, "ok": x + cols * 6 * s <= 236 and len(t) <= cols})


def render(page: int, kind: int, muted: bool, sounding: bool, d: dict, led_phase: int | None = None) -> Panel:
    P, p = PAL, Panel()
    hint = re.search(r'#define KEY_HINT "([^"]+)"', SRC.split("#else")[0] if muted else SRC.split("#else")[1]).group(1)
    p.fill(0, 0, 240, 240, P["UI_BG"])
    p.text(10, 6, "Baby Monitor", 2, P["UI_TEXT"], P["UI_BG"], "title")
    p.text(10, 27, hint, 1, P["UI_ACCENT"], P["UI_BG"], "key hint")
    p.text(24, 229, "Prototype - not a medical device", 1, P["UI_SECOND"], P["UI_BG"], "footer")
    tint = [P["UI_OK_TINT"], P["UI_BAD_TINT"], P["UI_WARN_TINT"]][kind]
    ink = [P["UI_OK"], P["UI_BAD"], P["UI_WARN"]][kind]
    p.round(G["CARD_X"], G["ST_Y"], G["CARD_W"], G["ST_H"], 10, tint)
    titles = ["ROOM", "SENSORS & AUDIO", "EVENTS & NETWORK"]
    labels = [["Crying", "Temperature", "Humidity", "Light", "Network"], ["P(cry)", "Audio", "Cover (prox)", "Tilt"],
              ["Events", "Queued", "Network", "Last event"]]
    p.round(G["CARD_X"], G["CT_Y"], G["CARD_W"], G["CT_H"], 12, P["UI_CARD"])
    p.text(18, G["CT_Y"] + 8, titles[page], 1, P["UI_SECOND"], P["UI_CARD"], "card title")
    for r, lab in enumerate(labels[page]):
        y = G["ROW_Y0"] + r * G["ROW_H"]
        if r:
            p.fill(18, y - 1, G["CARD_W"] - 20, 1, P["UI_LINE"])
        p.text(18, y + 8, lab, 1, P["UI_SECOND"], P["UI_CARD"], f"label {lab}")
    p.text(214, 10, f"{page + 1}/3", 1, P["UI_SECOND"], P["UI_BG"], "page")
    p.field(18, G["ST_Y"] + 9, ["NORMAL", "ALERT", "FAULT"][kind], 7, 2, ink, tint, "state")
    chip = ("MUTED (ALARM)" if sounding else "BUZZER MUTED") if muted else ("SOUND" if sounding else "")
    p.field(140, G["ST_Y"] + 13, chip, 14, 1, P["UI_WARN"] if muted else P["UI_BAD"], tint, "chip")

    def val(row, t, fg):
        p.field(G["VAL_X"], G["ROW_Y0"] + row * G["ROW_H"] + 4, t, G["VAL_COLS"], 2, fg, P["UI_CARD"], f"value r{row} {t}")
    for row, (t, c) in enumerate(d[page]):
        val(row, t, P[c])
    if page == 2:
        p.field(18, G["ROW_Y0"] + 3 * G["ROW_H"] + 20, d["last"], 33, 1, P["UI_TEXT"], P["UI_CARD"], "last event")
    if led_phase:
        p.round(30, 96, 180, 48, 12, P["UI_ACC_TINT"])
        p.field(48, 112, f"LED TEST {led_phase}/3", 12, 2, P["UI_ACCENT"], P["UI_ACC_TINT"], "led test")
    return p


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    normal = {0: [("quiet", "UI_TEXT"), ("28.9 C", "UI_TEXT"), ("88 %", "UI_TEXT"), ("0 lx", "UI_TEXT"), ("online", "UI_OK")],
              1: [("0.12", "UI_TEXT"), ("ok", "UI_TEXT"), ("0", "UI_TEXT"), ("1 deg", "UI_TEXT")],
              2: [("1234", "UI_TEXT"), ("0", "UI_TEXT"), ("online", "UI_OK")], "last": "rh_high start 88.0"}
    worst = {0: [("CRYING?", "UI_BAD"), ("STALE", "UI_WARN"), ("FAULT", "UI_WARN"), ("12000 lx", "UI_TEXT"), ("OFFLINE", "UI_WARN")],
             1: [("0.97", "UI_TEXT"), ("FAULT", "UI_WARN"), ("FAULT", "UI_WARN"), ("180 deg", "UI_TEXT")],
             2: [("4294967295", "UI_TEXT"), ("64", "UI_TEXT"), ("OFFLINE", "UI_WARN")], "last": "x" * 23}
    cases = [("p1_normal_muted", 0, 0, True, False, normal, None), ("p2_normal_muted", 1, 0, True, False, normal, None),
             ("p3_normal_muted", 2, 0, True, False, normal, None), ("p1_alert_muted_alarm", 0, 1, True, True, worst, None),
             ("p1_fault_product_sound", 0, 2, False, True, worst, None), ("p2_worst", 1, 2, True, True, worst, None),
             ("p3_worst", 2, 1, True, True, worst, None), ("led_test_overlay", 0, 0, True, False, normal, 2)]
    report = {"note": "HOST PREVIEW (Python re-implementation of task_ui.c drawing) - not device evidence", "cases": {}}
    for name, page, kind, muted, snd, data, led in cases:
        p = render(page, kind, muted, snd, data, led)
        big = p.img.resize((480, 480), Image.NEAREST)
        big.save(OUT / f"lcd_{name}.png")
        report["cases"][name] = [f for f in p.fits if not f["ok"]]
    (OUT / "lcd_fit_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    bad = {k: v for k, v in report["cases"].items() if v}
    print("fit problems:", json.dumps(bad, indent=1) if bad else "none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
