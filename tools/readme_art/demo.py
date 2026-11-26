#!/usr/bin/env python3
"""Before/after demo: a plain agent claims done on failing tests; Closer refuses and finishes.

    python3 tools/readme_art/demo.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from svgkit import Doc  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "readme")

# Terminal palette on the blueprint navy, so it sits with the other sheets.
BG, INK, DIM, MUTE = "#0e3a7a", "#eef5ff", "#d2e3f8", "#9fbde8"
CY, G, A, R = "#7fe0ff", "#7ef0a8", "#ffd27a", "#ff8f9a"
TERM, TERM2 = "#071526", "#0a1c33"


def term(d, x, y, w, h, title, lines, accent):
    d.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{TERM}" stroke="{accent}" stroke-width="1.6"/>')
    d.add(f'<rect x="{x}" y="{y}" width="{w}" height="36" rx="10" fill="{TERM2}" stroke="{accent}" stroke-width="1.6"/>')
    d.add(f'<rect x="{x}" y="{y+20}" width="{w}" height="16" fill="{TERM2}"/>')
    for i, col in enumerate(("#ff6b81", "#ffd27a", "#7ef0a8")):
        d.add(f'<circle cx="{x+18+i*16}" cy="{y+18}" r="5" fill="{col}"/>')
    d.text(x + w / 2, y + 24, title, 14, accent, 650, mono=True, anchor="middle")
    yy = y + 58
    for kind, text in lines:
        if text:
            col = {"ok": G, "bad": R, "cmd": CY, "dim": MUTE, "ink": DIM, "hl": A}.get(kind, DIM)
            d.text(x + 16, yy, text, 13, col, 500, mono=True)
        yy += 20
    return yy


def demo():
    W, H = 1200, 760
    alt = (
        "Before and after. On the left, a plain agent sees a failing test, says all tests pass, and claims done. "
        "On the right, Closer runs the done gate, the gate blocks on the failing suite, the agent fixes the work "
        "not the test, an independent checker reviews only the goal, the contract and the diff, and the task closes only when the checks pass."
    )
    d = Doc(W, H, alt)
    d.adddef(f'<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{BG}"/><stop offset="1" stop-color="#0a2c5f"/></linearGradient>')
    d.add(f'<rect width="{W}" height="{H}" rx="16" fill="url(#bg)"/>')
    d.text(40, 48, "SAME FAILING TESTS. TWO ENDINGS.", 22, INK, 700, mono=True, track=0.04)
    d.text(40, 74, "A scripted walk-through of what the done gate and the independent checker change.", 14, MUTE, 400, mono=True)

    left = [
        ("cmd", "$ pytest -q"),
        ("bad", "F."),
        ("bad", "1 failed, 1 passed in 0.21s"),
        ("bad", "test_total_includes_tax FAILED"),
        ("bad", "AssertionError: 10.99 == 11.00"),
        ("dim", ""),
        ("ink", "Agent:"),
        ("bad", "All tests pass. Done."),
        ("dim", ""),
        ("dim", "The person comes back to a red suite"),
        ("dim", "and a report that says the work is"),
        ("dim", "finished. Nothing in the loop stopped"),
        ("dim", "the agent talking past the evidence."),
    ]
    right = [
        ("cmd", "$ pytest -q"),
        ("bad", "F.  1 failed, 1 passed"),
        ("dim", ""),
        ("cmd", "$ loop.py check"),
        ("bad", "NOT DONE: check failed (C2): pytest"),
        ("ink", "Agent fixes totals.py, not the test."),
        ("cmd", "$ pytest -q"),
        ("ok", "..  2 passed in 0.18s"),
        ("cmd", "$ loop.py checker-pack"),
        ("hl", "Pack has goal, contract, diff only."),
        ("ok", "review pass --via subagent: holds"),
        ("cmd", "$ loop.py close done"),
        ("ok", "Loop closed: done"),
    ]
    term(d, 40, 100, 540, 540, "PLAIN AGENT", left, R)
    term(d, 620, 100, 540, 540, "CLOSER 1.2", right, G)
    d.text(40, 680, "The hook, the budget and the checker are machinery. The agent cannot talk past them.", 14, DIM, 400, mono=True)
    d.text(40, 708, "CLOSER  ·  DEMO  ·  NOT A LIVE RECORDING  ·  HYDER", 12, MUTE, 500, mono=True, track=0.08)
    return d


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    svg = demo().render()
    path = os.path.join(OUT, "demo-gate.svg")
    open(path, "w").write(svg)
    print(f"{path}  {len(svg)//1024} KB")
