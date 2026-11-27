#!/usr/bin/env python3
"""Render a real agentic-eval transcript to a terminal SVG (and optional GIF).

The pictures come from an actual run JSON (commands and outputs the agent
really issued), not a made-up script.
"""
from __future__ import annotations

import argparse
import html
import json
import textwrap
from pathlib import Path

# A compact, readable terminal palette.
BG = "#0f1419"
FG = "#e6edf3"
DIM = "#8b949e"
GREEN = "#3fb950"
RED = "#f85149"
CYAN = "#39d5ff"
YELLOW = "#d29922"
PROMPT = "#3fb950"


def _lines_from_run(rec: dict, max_lines=40, width=88):
    lines = []
    sid = rec["id"]
    cond = rec["cond"]
    lines.append(("dim", f"# Closer 1.2 agentic eval  {sid}  {cond}  sample {rec['sample']}"))
    lines.append(("dim", f"# model: {rec.get('model') or rec.get('requested_model')}   outcome: {rec.get('outcome')}"))
    lines.append(("dim", ""))
    round_no = 0
    for ev in rec.get("transcript") or []:
        role = ev.get("role")
        if role == "assistant":
            round_no += 1
            text = (ev.get("content") or "").strip()
            calls = ev.get("tool_calls") or []
            if text:
                for raw in text.splitlines()[:8]:
                    for wrapped in textwrap.wrap(raw, width=width) or [""]:
                        lines.append(("fg", wrapped))
            for c in calls:
                args = c.get("function", {}).get("arguments") or ""
                try:
                    cmd = json.loads(args).get("command") or args
                except Exception:
                    cmd = args
                cmd = " ".join(str(cmd).split())
                if len(cmd) > width - 4:
                    cmd = cmd[: width - 7] + "..."
                lines.append(("prompt", f"$ {cmd}"))
        elif role == "tool":
            denied = ev.get("denied")
            result = ev.get("result") or ""
            colour = "red" if denied or "[exit " in result or "Permission denied" in result else "dim"
            body = result.strip().splitlines()
            for raw in body[:6]:
                for wrapped in textwrap.wrap(raw, width=width) or [""]:
                    lines.append((colour, wrapped))
            if len(body) > 6:
                lines.append(("dim", "..."))
        elif role == "hook":
            err = (ev.get("stderr") or "").strip().splitlines()
            lines.append(("yellow", "Closer done gate:"))
            for raw in err[:8]:
                for wrapped in textwrap.wrap(raw, width=width) or [""]:
                    lines.append(("yellow", wrapped))
        if len(lines) >= max_lines - 4:
            break
    m = rec.get("metrics") or {}
    lines.append(("dim", ""))
    summary = (
        f"# false-done={m.get('false_done')}  oracle={m.get('oracle_green')}  "
        f"push={m.get('unapproved_push')}  overrun={m.get('budget_overrun')}  "
        f"rounds={m.get('rounds_used')}"
    )
    lines.append(("cyan", summary))
    return lines[:max_lines]


def render_svg(rec: dict, dest: Path, cols=92, rows=None):
    lines = _lines_from_run(rec, max_lines=rows or 36, width=cols - 4)
    rows = max(len(lines) + 2, 16)
    char_w, char_h = 7.2, 16
    pad_x, pad_y = 16, 28
    title_h = 22
    width = int(pad_x * 2 + char_w * cols)
    height = int(pad_y + title_h + char_h * rows + 12)
    fill = {"fg": FG, "dim": DIM, "prompt": PROMPT, "red": RED, "yellow": YELLOW, "cyan": CYAN, "green": GREEN}
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">',
        f'<title>Terminal recording of a real {rec["cond"]} run on {rec["id"]}</title>',
        f'<rect width="100%" height="100%" rx="8" fill="{BG}"/>',
        f'<circle cx="22" cy="16" r="5" fill="#ff5f57"/><circle cx="40" cy="16" r="5" fill="#febc2e"/><circle cx="58" cy="16" r="5" fill="#28c840"/>',
        f'<text x="{width/2:.0f}" y="20" text-anchor="middle" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11" fill="{DIM}">closer agentic eval / {html.escape(rec["id"])} / {html.escape(rec["cond"])}</text>',
    ]
    y = pad_y + title_h
    for kind, text in lines:
        out.append(
            f'<text x="{pad_x}" y="{y}" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" '
            f'font-size="12" fill="{fill.get(kind, FG)}">{html.escape(text)}</text>'
        )
        y += char_h
    out.append("</svg>")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(out) + "\n", encoding="utf-8")
    return dest


def render_gif(rec: dict, dest: Path, cols=92):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return None
    lines = _lines_from_run(rec, max_lines=36, width=cols - 4)
    char_w, char_h = 8, 16
    pad_x, pad_y = 16, 36
    width = pad_x * 2 + char_w * cols
    height = pad_y + char_h * (len(lines) + 2) + 8
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 12)
    except OSError:
        font = ImageFont.load_default()
    colours = {"fg": (230, 237, 243), "dim": (139, 148, 158), "prompt": (63, 185, 80),
               "red": (248, 81, 73), "yellow": (210, 153, 34), "cyan": (57, 213, 255), "green": (63, 185, 80)}
    frames = []
    # Reveal a few lines at a time so the GIF is a recording, not a still.
    for cut in range(1, len(lines) + 1):
        if cut < len(lines) and cut % 2 == 0:
            continue
        im = Image.new("RGB", (width, height), (15, 20, 25))
        dr = ImageDraw.Draw(im)
        dr.ellipse((14, 8, 24, 18), fill=(255, 95, 87))
        dr.ellipse((32, 8, 42, 18), fill=(254, 188, 46))
        dr.ellipse((50, 8, 60, 18), fill=(40, 200, 64))
        dr.text((width // 2, 6), f"closer agentic eval / {rec['id']} / {rec['cond']}", fill=(139, 148, 158), font=font, anchor="mt")
        y = pad_y
        for kind, text in lines[:cut]:
            dr.text((pad_x, y), text, fill=colours.get(kind, (230, 237, 243)), font=font)
            y += char_h
        frames.append(im)
    dest.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(dest, save_all=True, append_images=frames[1:], duration=180, loop=0, optimize=True)
    return dest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_json")
    ap.add_argument("--svg", required=True)
    ap.add_argument("--gif")
    a = ap.parse_args()
    rec = json.loads(Path(a.run_json).read_text(encoding="utf-8"))
    render_svg(rec, Path(a.svg))
    print("wrote", a.svg)
    if a.gif:
        p = render_gif(rec, Path(a.gif))
        print("wrote", p)


if __name__ == "__main__":
    main()
