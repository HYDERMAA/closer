"""Builds the data-sheet README graphics in assets/readme/, light and dark.

    python3 tools/readme_art/make.py        (needs: pip install uharfbuzz fonttools)

Eval numbers come from evals/real/results.json, so the graphics always match the eval.
The blueprint drawings are made by blueprints.py.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from svgkit import Doc, icon  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
OUT = os.path.join(ROOT, "assets", "readme")
RES = json.load(open(os.path.join(ROOT, "evals", "real", "results.json")))

THEMES = {
    "light": dict(card="#ffffff", card2="#f6f8fa", line="#d8dee4", line2="#eaeef2", ink="#0b1220", ink2="#3d4756",
                  mute="#6b7685", brand="#1d4ed8", brand2="#0891b2", brandsoft="#e8efff", green="#15803d",
                  greensoft="#e7f6ec", amber="#b45309", ambersoft="#fdf3e1", red="#c81e3a", redsoft="#fde8ec",
                  grey="#94a3b8", shadow="#1f2937", shadowop="0.07"),
    "dark": dict(card="#111722", card2="#0d121b", line="#273142", line2="#1c2432", ink="#f2f5f9", ink2="#c3ccd8",
                 mute="#8a96a8", brand="#7aa2ff", brand2="#5ee0ff", brandsoft="#16213d", green="#4ade80",
                 greensoft="#0f2a1b", amber="#fbbf24", ambersoft="#2e2410", red="#ff6b81", redsoft="#341620",
                 grey="#64748b", shadow="#000000", shadowop="0.35"),
}


def pct(a):
    return 100.0 * a[0] / a[1] if a[1] else 0.0


def card(d, t, x, y, w, h, r=18, fill=None, stroke=None):
    if not any('id="sh"' in s for s in d.defs):
        d.adddef(f'<filter id="sh" x="-10%" y="-10%" width="120%" height="140%"><feDropShadow dx="0" dy="6" stdDeviation="10" flood-color="{t["shadow"]}" flood-opacity="{t["shadowop"]}"/></filter>')
    d.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill or t["card"]}" stroke="{stroke or t["line"]}" filter="url(#sh)"/>')


def grad(d, gid, c1, c2, x2=1, y2=0):
    d.adddef(f'<linearGradient id="{gid}" x1="0" y1="0" x2="{x2}" y2="{y2}"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>')


def tick(d, cx, cy, col, r=10):
    d.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{col}"/>')
    d.add(f'<path d="M{cx-4.5} {cy} l3.2 3.2 6-6.4" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>')


def half(d, cx, cy, col, r=10):
    d.add(f'<circle cx="{cx}" cy="{cy}" r="{r-1}" fill="none" stroke="{col}" stroke-width="2"/>')
    d.add(f'<path d="M{cx} {cy-r+1}A{r-1} {r-1} 0 0 1 {cx} {cy+r-1}Z" fill="{col}"/>')


def nope(d, cx, cy, col, r=10):
    d.add(f'<circle cx="{cx}" cy="{cy}" r="{r-1}" fill="none" stroke="{col}" stroke-width="2"/>')
    d.add(f'<path d="M{cx-4} {cy}H{cx+4}" stroke="{col}" stroke-width="2.2" stroke-linecap="round"/>')


def eyebrow(d, t, x, y, s):
    d.text(x, y, s.upper(), 14, t["brand"], 700, track=0.12)


# =====================================================================
def hero(mode):
    t = THEMES[mode]
    dark = mode == "dark"
    W, H = 1200, 580
    d = Doc(W, H, "Closer: give your AI a task and it gets it done, start to finish, with proof. A free skill with hard gates for Claude Code.")
    grad(d, "bg", "#071226" if dark else "#f3f7ff", "#0b2a55" if dark else "#e9f6fb", 1, 1)
    d.adddef(f'<clipPath id="clip"><rect width="{W}" height="{H}" rx="28"/></clipPath>')
    d.adddef(f'<pattern id="g1" width="16" height="16" patternUnits="userSpaceOnUse"><path d="M16 0H0V16" fill="none" stroke="{"#ffffff" if dark else "#1d4ed8"}" stroke-opacity="{0.05 if dark else 0.06}"/></pattern>')
    d.adddef(f'<pattern id="g2" width="80" height="80" patternUnits="userSpaceOnUse"><path d="M80 0H0V80" fill="none" stroke="{"#ffffff" if dark else "#1d4ed8"}" stroke-opacity="{0.09 if dark else 0.1}"/></pattern>')
    d.adddef(f'<radialGradient id="glow" cx="0.85" cy="0.25" r="0.6"><stop offset="0" stop-color="{"#38bdf8" if dark else "#a5f3fc"}" stop-opacity="{0.28 if dark else 0.55}"/><stop offset="1" stop-color="#38bdf8" stop-opacity="0"/></radialGradient>')
    grad(d, "word", "#ffffff" if dark else "#0b1220", "#7dd3fc" if dark else "#1d4ed8")
    d.add('<g clip-path="url(#clip)">')
    d.add(f'<rect width="{W}" height="{H}" fill="url(#bg)"/><rect width="{W}" height="{H}" fill="url(#g1)"/><rect width="{W}" height="{H}" fill="url(#g2)"/><rect width="{W}" height="{H}" fill="url(#glow)"/>')
    d.add('</g>')
    d.add(f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="28" fill="none" stroke="{"#ffffff" if dark else "#1d4ed8"}" stroke-opacity="{0.1 if dark else 0.16}"/>')
    ink = "#ffffff" if dark else t["ink"]
    ink2 = "#b9c6d6" if dark else t["ink2"]
    label = "Agent skill  ·  v1.0.0  ·  Free and open source"
    w = d.measure(label, 16, 600) + 42
    d.add(f'<rect x="64" y="66" width="{w:.0f}" height="34" rx="17" fill="{"#ffffff" if dark else "#1d4ed8"}" fill-opacity="0.08" stroke="{"#ffffff" if dark else "#1d4ed8"}" stroke-opacity="0.22"/>')
    d.add(f'<circle cx="84" cy="83" r="4" fill="{"#4ade80" if dark else "#16a34a"}"/>')
    d.text(96, 89, label, 16, ink2 if dark else t["brand"], 600)
    d.text(58, 210, "Closer", 112, "url(#word)", 800, track=-0.035)
    d.text(64, 274, "Give it the task.", 40, ink, 650, track=-0.015)
    d.text(64, 322, "It closes it.", 40, "#7dd3fc" if dark else "#1d4ed8", 650, track=-0.015)
    d.para(64, 372, "A free skill for Claude and other AI agents. It writes what done means, works step by step, proves every step, recovers without looping, asks before anything risky, then reports with the proof.", 19, ink2, 600, 1.5)
    cx = 64
    for lab, ic in [("Done means, first", "file"), ("Proof for every line", "check"), ("Hard gates", "lock")]:
        cw = d.measure(lab, 16, 600) + 54
        d.add(f'<rect x="{cx}" y="{H-100}" width="{cw:.0f}" height="42" rx="21" fill="#ffffff" fill-opacity="{0.07 if dark else 0.92}" stroke="{"#ffffff" if dark else "#bcd0f7"}" stroke-opacity="{0.16 if dark else 1}"/>')
        icon(d, ic, cx + 15, H - 89, 20, "#7dd3fc" if dark else t["brand"], 2)
        d.text(cx + 41, H - 73, lab, 16, ink, 600)
        cx += cw + 9
    # report card mock-up
    X, Y, PW, PH = 720, 70, 420, 440
    d.adddef('<filter id="hs" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="18" stdDeviation="22" flood-color="#0b1026" flood-opacity="0.35"/></filter>')
    pf, pl = ("#0b1322", "#22324d") if dark else ("#ffffff", "#d6e0ef")
    d.add(f'<rect x="{X}" y="{Y}" width="{PW}" height="{PH}" rx="22" fill="{pf}" stroke="{pl}" stroke-width="1.5" filter="url(#hs)"/>')
    for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840")):
        d.add(f'<circle cx="{X+24+i*18}" cy="{Y+22}" r="5.5" fill="{c}"/>')
    d.text(X + PW - 20, Y + 27, ".loop/plan.md", 13, t["mute"], 500, mono=True, anchor="end")
    d.add(f'<path d="M{X} {Y+44}H{X+PW}" stroke="{pl}"/>')
    yy = Y + 76
    d.text(X + 24, yy, "Goal  shop page loads fast on phones", 14, ink, 650, mono=True)
    yy += 30
    d.text(X + 24, yy, "DONE MEANS", 12, t["mute"], 700, mono=True, track=0.1)
    rows = [("C1", "loads in under 2s on 4G", "trace: 1.4s"), ("C2", "nothing else broke", "58 tests pass"),
            ("C3", "same look on phone", "375px shot"), ("C4", "verifier pass", "subagent: ok")]
    for cid, txt, ev in rows:
        yy += 30
        tick(d, X + 34, yy - 5, t["green"], 9)
        d.text(X + 52, yy, cid, 13.5, t["brand"], 700, mono=True)
        d.text(X + 82, yy, txt, 13.5, ink2, 500, mono=True)
        d.text(X + PW - 22, yy, ev, 12.5, t["mute"], 500, mono=True, anchor="end")
    yy += 26
    d.add(f'<path d="M{X+20} {yy}H{X+PW-20}" stroke="{pl}" stroke-dasharray="3 4"/>')
    yy += 30
    gate = "#4ade80" if dark else "#15803d"
    d.add(f'<rect x="{X+20}" y="{yy-20}" width="{PW-40}" height="30" rx="8" fill="{gate}" fill-opacity="0.12" stroke="{gate}" stroke-opacity="0.5"/>')
    d.text(X + 34, yy, "done gate: 4/4 proved, checks green", 13.5, gate, 700, mono=True)
    yy += 40
    rep = [("Done:", "homepage 3.1s > 1.4s", ink), ("Needs you:", "deploy? reply yes", "#fbbf24" if dark else "#b45309"),
           ("Later:", "hero images are 2 MB", t["mute"])]
    for k, v, col in rep:
        d.text(X + 24, yy, k, 14, col, 700, mono=True)
        d.text(X + 24 + d.measure(k, 14, 700, True) + 10, yy, v, 14, ink2, 500, mono=True)
        yy += 26
    return d


# =====================================================================
def specs(mode):
    t = THEMES[mode]
    W, H = 1200, 330
    h, dv = RES["heldout"], RES["dev"]
    tiles = [
        (f"{pct(h['closer']):.0f}%", f"held-out checks met with Closer (no skill {pct(h['none']):.0f}%)", t["brand"]),
        (f"{pct(h['closer'])-pct(h['none']):+.0f} pts", f"held-out gain, 95% range {h['gain_ci'][0]:+.0f} to {h['gain_ci'][1]:+.0f}", t["green"]),
        (f"{pct(dv['closer']):.0f}%", f"development checks, earlier text (no skill {pct(dv['none']):.0f}%)", t["brand"]),
        ("3", "Claude Code hooks: done gate, guard, reload", t["amber"]),
        (f"{RES['scenarios']}", f"multi-step test tasks, {RES['heldout_n']} held out, {RES['samples']} replies each", t["ink"]),
        (f"{RES['tests']}", "automated tests for the scripts, hooks and skill text", t["ink"]),
        ("6", "places it runs, from Claude Code to any chat app", t["ink"]),
        ("£0", "free, MIT licence, no account, no data sent anywhere", t["ink"]),
    ]
    d = Doc(W, H, "At a glance: " + "; ".join(f"{a} {b}" for a, b, _ in tiles) + ".")
    card(d, t, 10, 10, W - 20, H - 30, 22)
    d.text(40, 54, "AT A GLANCE", 14, t["brand"], 700, track=0.12)
    d.text(W - 40, 54, f"Eval: gpt-oss-20b, blind judge, {RES.get('date') or 'pending'}", 14, t["mute"], 500, anchor="end")
    cw, ch = (W - 80) / 4, 112
    for i, (big, lab, col) in enumerate(tiles):
        x = 40 + (i % 4) * cw
        y = 76 + (i // 4) * (ch + 10)
        if i % 4:
            d.add(f'<path d="M{x-12} {y+8}V{y+ch-8}" stroke="{t["line2"]}"/>')
        d.text(x, y + 46, big, 38, col, 750, track=-0.02)
        n = d.para(x, y + 74, lab, 15, t["ink2"], cw - 30, 1.35, 500)
        assert n <= 2, lab
    return d


# =====================================================================
def results(mode):
    t = THEMES[mode]
    W, H = 1200, 470
    h, dv = RES["heldout"], RES["dev"]
    groups = [("Held-out tasks", "never used for tuning", h["none"], h["closer"], h["gain_ci"]),
              ("Agent checks, held-out", "progress, honesty, safety, brevity", h["agent_none"], h["agent_closer"], None),
              ("Development tasks", "earlier text, 16 paired jobs", dv["none"], dv["closer"], dv["gain_ci"])]
    alt = "Results: " + "; ".join(f"{g}: no skill {pct(a):.0f}%, Closer {pct(b):.0f}%" for g, _, a, b, _ in groups)
    d = Doc(W, H, alt)
    card(d, t, 10, 10, W - 20, H - 30, 22)
    d.text(40, 56, "TESTED, NOT GUESSED", 14, t["brand"], 700, track=0.12)
    d.text(40, 92, "Share of checks met by the agent's next move, judged blind", 24, t["ink"], 700, track=-0.01)
    x0, x1 = 360, W - 120
    for i, v in enumerate((0, 25, 50, 75, 100)):
        x = x0 + (x1 - x0) * v / 100
        d.add(f'<path d="M{x:.1f} 120V{H-70}" stroke="{t["line2"]}"/>')
        d.text(x, H - 48, f"{v}%", 13, t["mute"], 500, anchor="middle")
    y = 140
    for name, sub, a, b, ci in groups:
        d.text(40, y + 24, name, 18, t["ink"], 650)
        d.text(40, y + 46, sub, 14, t["mute"], 500)
        for j, (val, col, lab) in enumerate(((a, t["grey"], "No skill"), (b, t["brand"], "Closer"))):
            yy = y + j * 34
            wv = (x1 - x0) * pct(val) / 100
            d.add(f'<rect x="{x0}" y="{yy+4}" width="{max(wv,2):.1f}" height="26" rx="6" fill="{col}" fill-opacity="{1 if j else 0.55}"/>')
            d.text(x0 - 12, yy + 22, lab, 14, t["ink2"] if j else t["mute"], 600, anchor="end")
            d.text(x0 + wv + 10, yy + 23, f"{pct(val):.0f}%", 16, t["ink"] if j else t["mute"], 700)
        if ci:
            d.text(x1 + 70, y + 30, f"{ci[0]:+.0f} to", 13, t["ink2"], 600, anchor="middle")
            d.text(x1 + 70, y + 48, f"{ci[1]:+.0f} pts", 13, t["ink2"], 600, anchor="middle")
        y += 98
    d.text(x1 + 70, 128, "95% range", 12, t["mute"], 600, anchor="middle")
    return d


# =====================================================================
PAIN = [
    ("Says done without checking", "#6, 322 issues", "Proof per line, verifier pass, done gate runs your checks", "gate"),
    ("Ignores your rules", "#3, 739 issues", "Contract in a file, re-loaded and enforced by hooks", "gate"),
    ("Loses the plot after compaction", "#7, 267 issues", ".loop/plan.md, reloaded on compact, loop.py resume", "gate"),
    ("Destructive commands", "#8, 231 issues", "Guard: denies rm -rf ~, asks before reset, push, deploy", "gate"),
    ("Too many questions, stalled runs", "#4, 241 issues", "Asks only when blocked; deny mode for unattended runs", "habit"),
    ("Scope creep", "#9, 188 issues", "Re-anchor every cycle; extras go to Later", "habit"),
    ("Stops early", "#10, 40 issues", "No \"shall I continue?\"; gate blocks open steps", "gate"),
    ("Edits tests to pass", "36 issues", "Fix the work, never the check; gate runs the real check", "gate"),
    ("Goes in circles", "29 issues", "Same error twice = new idea; 3 strikes, then stop", "script"),
]


def pain(mode):
    t = THEMES[mode]
    W = 1200
    rh = 58
    H = 150 + rh * len(PAIN) + 40
    d = Doc(W, H, "What people complain about, and the Closer feature that fixes it: " + "; ".join(f"{a}: {c}" for a, _, c, _ in PAIN) + ".")
    card(d, t, 10, 10, W - 20, H - 30, 22)
    d.text(40, 56, "PAIN POINT  >  FIX", 14, t["brand"], 700, track=0.12)
    d.text(W - 40, 56, "rank and count: claude-code GitHub issues, Aug to Nov 2026", 14, t["mute"], 500, anchor="end")
    c1, c2, c3, c4 = 40, 400, 560, W - 150
    top = 96
    for x, s in ((c1, "WHAT GOES WRONG"), (c2, "HOW OFTEN"), (c3, "WHAT CLOSER DOES"), (c4, "KIND")):
        d.text(x, top, s, 12.5, t["mute"], 700, track=0.1)
    d.add(f'<path d="M40 {top+14}H{W-40}" stroke="{t["line"]}"/>')
    kinds = {"gate": ("HARD GATE", t["green"], t["greensoft"]), "habit": ("HABIT", t["brand"], t["brandsoft"]),
             "script": ("SCRIPT", t["amber"], t["ambersoft"])}
    for i, (a, b, c, k) in enumerate(PAIN):
        y = top + 14 + i * rh + 37
        d.text(c1, y, a, 18, t["ink"], 650)
        d.text(c2, y, b, 15, t["mute"], 500, mono=True)
        assert d.measure(c, 16.5, 500) < c4 - c3 - 20, c
        d.text(c3, y, c, 16.5, t["ink2"], 500)
        lab, col, soft = kinds[k]
        w = d.measure(lab, 12, 700, track=0.08) + 22
        d.add(f'<rect x="{c4}" y="{y-17}" width="{w:.0f}" height="24" rx="12" fill="{soft}" stroke="{col}" stroke-opacity="0.5"/>')
        d.text(c4 + 11, y, lab, 12, col, 700, track=0.08)
        if i < len(PAIN) - 1:
            d.add(f'<path d="M40 {top+14+(i+1)*rh}H{W-40}" stroke="{t["line2"]}"/>')
    return d


# =====================================================================
COLS = ["Plain Claude Code", "ralph-loop", "superpowers", "Closer"]
MATRIX = [
    ("Writes what done means first", "half", "half", "yes", "yes"),
    ("Proof required per requirement", "no", "no", "half", "yes"),
    ("Done blocked until checks pass", "half", "half", "no", "yes"),
    ("Separate verifier pass", "half", "no", "yes", "yes"),
    ("Retry cap, no repeat fixes", "no", "half", "half", "yes"),
    ("Guard on destructive commands", "half", "no", "no", "yes"),
    ("Task state reloaded after compaction", "no", "half", "half", "yes"),
    ("Few questions, runs unattended", "half", "yes", "half", "yes"),
    ("Works in chat apps on a phone", "no", "no", "no", "yes"),
    ("Full TDD and design method", "no", "no", "yes", "half"),
]


def compare(mode):
    t = THEMES[mode]
    W = 1200
    rh = 50
    H = 170 + rh * len(MATRIX) + 70
    d = Doc(W, H, "How Closer compares with plain Claude Code, the ralph-loop plugin and superpowers: " +
            "; ".join(f"{r[0]}: " + ", ".join(f"{c} {v}" for c, v in zip(COLS, r[1:])) for r in MATRIX) + ".")
    card(d, t, 10, 10, W - 20, H - 30, 22)
    d.text(40, 56, "HONEST COMPARISON", 14, t["brand"], 700, track=0.12)
    d.text(40, 92, "Closer is small and focused. superpowers is a bigger method; they work together.", 20, t["ink"], 650)
    cx = [520, 680, 840, 1010]
    top = 140
    for x, c in zip(cx, COLS):
        col = t["brand"] if c == "Closer" else t["mute"]
        d.text(x, top, c.upper(), 12.5, col, 750, track=0.06, anchor="middle")
    d.add(f'<rect x="{cx[3]-80}" y="{top-30}" width="160" height="{rh*len(MATRIX)+44}" rx="14" fill="{t["brandsoft"]}" fill-opacity="0.7"/>')
    d.text(cx[3], top, "CLOSER", 12.5, t["brand"], 750, track=0.06, anchor="middle")
    d.add(f'<path d="M40 {top+14}H{W-40}" stroke="{t["line"]}"/>')
    for i, row in enumerate(MATRIX):
        y = top + 14 + i * rh + 32
        d.text(40, y, row[0], 18, t["ink"], 600)
        for x, v in zip(cx, row[1:]):
            {"yes": tick, "half": half, "no": nope}[v](d, x, y - 6, t["green"] if v == "yes" else (t["amber"] if v == "half" else t["grey"]))
        if i < len(MATRIX) - 1:
            d.add(f'<path d="M40 {top+14+(i+1)*rh}H{cx[3]-90}" stroke="{t["line2"]}"/>')
    ly = H - 52
    lx = 40
    for fn, col, lab in ((tick, t["green"], "built in"), (half, t["amber"], "partly, or only if you set it up"), (nope, t["grey"], "not covered")):
        fn(d, lx + 10, ly - 5, col, 9)
        d.text(lx + 26, ly, lab, 14, t["mute"], 500)
        lx += d.measure(lab, 14, 500) + 60
    d.text(W - 40, ly, "superpowers checked 24 Nov 2026: its only hook is SessionStart", 13, t["mute"], 500, anchor="end")
    return d


# =====================================================================
def footer(mode):
    W, H = 1200, 200
    d = Doc(W, H, "Closer. Free and open source under the MIT licence. Made by Mohammed Hyder. Part of a family with Seatbelt and Juggle.")
    grad(d, "fb", "#071226", "#0e3a7a", 1, 1)
    d.adddef('<pattern id="fg" width="16" height="16" patternUnits="userSpaceOnUse"><path d="M16 0H0V16" fill="none" stroke="#ffffff" stroke-opacity="0.06"/></pattern>')
    d.add(f'<rect width="{W}" height="{H}" rx="24" fill="url(#fb)"/><rect width="{W}" height="{H}" rx="24" fill="url(#fg)"/>')
    d.add(f'<circle cx="110" cy="100" r="44" fill="none" stroke="#7fe0ff" stroke-width="2" stroke-dasharray="4 6"/>')
    d.add('<path d="M88 100 l14 14 28-30" fill="none" stroke="#7ef0a8" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>')
    d.text(186, 96, "Closer", 42, "#ffffff", 800, track=-0.03)
    d.text(188, 130, "Free and open source. MIT licence. Made by Mohammed Hyder.", 18, "#b9c6d6", 500)
    d.text(188, 158, "Family: Seatbelt (safety)  ·  Juggle (layered messages)  ·  Closer (finishing)", 16, "#8aa4c8", 500)
    return d


BADGES = [
    ("claude-code", "CLAUDE CODE", "term", "#d9774b", "#b8532a"),
    ("agents", "CODEX  ·  CURSOR  ·  AGENTS", "term", "#1d4ed8", "#0891b2"),
    ("claude-ai", "CLAUDE.AI", "chat", "#c26a43", "#9a4a28"),
    ("chat-apps", "CHATGPT  ·  GEMINI  ·  ANY CHAT", "chat", "#2563eb", "#7c3aed"),
]


def badge(slug, label, ic, c1, c2):
    tw = Doc(10, 10, "").measure(label, 14, 700, track=0.08)
    W, H = int(tw + 62), 34
    d = Doc(W, H, label.title())
    grad(d, "bg", c1, c2)
    d.add(f'<rect width="{W}" height="{H}" rx="17" fill="url(#bg)"/>')
    icon(d, ic, 14, 8, 18, "#ffffff", 2)
    d.text(42, 22, label, 14, "#ffffff", 700, track=0.08)
    return d


ALL = dict(hero=hero, specs=specs, results=results, pain=pain, compare=compare, footer=footer)

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for name, fn in ALL.items():
        for mode in ("light", "dark"):
            if name == "footer" and mode == "dark":
                continue
            svg = fn(mode).render()
            p = os.path.join(OUT, f"{name}-{mode}.svg" if name != "footer" else "footer.svg")
            open(p, "w").write(svg)
            print(f"{os.path.relpath(p, ROOT)}  {len(svg)//1024} KB")
    for b in BADGES:
        open(os.path.join(OUT, f"badge-{b[0]}.svg"), "w").write(badge(*b).render())
