"""Blueprint-style engineering drawings of how Closer works, for the README.

    python3 tools/readme_art/blueprints.py

Writes assets/readme/bp-*.svg. One version each: the blueprint sheet has its own background,
so it reads the same on GitHub's light and dark themes. Text is turned into paths (svgkit).
Every box is taken from SKILL.md and scripts/loop.py, so update this file when they change.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from svgkit import Doc  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "readme")
VERSION = "1.2.0"
TOTAL = 5

BG, BG2 = "#0e3a7a", "#0a2c5f"
INK = "#eef5ff"      # main line work and titles
CY = "#7fe0ff"       # flow lines, numbers
DIM = "#d2e3f8"      # body text
FAINT = "#9fbde8"    # small print
G, A, R = "#7ef0a8", "#ffd27a", "#ff8f9a"
W = 1100
M = 30               # inner frame inset

S_HEAD, S_TITLE, S_BODY, S_SMALL = 25, 16.5, 14.5, 12.5


class Sheet:
    def __init__(self, h, no, title, subtitle, alt):
        self.h = h
        self.d = Doc(W, h, alt)
        self.no, self.title = no, title
        d = self.d
        d.adddef(f'<linearGradient id="bpbg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{BG}"/><stop offset="1" stop-color="{BG2}"/></linearGradient>')
        d.adddef('<pattern id="minor" width="12" height="12" patternUnits="userSpaceOnUse"><path d="M12 0H0V12" fill="none" stroke="#ffffff" stroke-opacity="0.055" stroke-width="1"/></pattern>')
        d.adddef('<pattern id="major" width="60" height="60" patternUnits="userSpaceOnUse"><path d="M60 0H0V60" fill="none" stroke="#ffffff" stroke-opacity="0.11" stroke-width="1"/></pattern>')
        for name, col in (("c", CY), ("i", INK), ("g", G), ("a", A), ("r", R), ("f", FAINT)):
            d.adddef(f'<marker id="ah{name}" viewBox="0 0 12 12" refX="11" refY="6" markerWidth="11" markerHeight="11" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M0 1.5 L12 6 L0 10.5 L3 6 z" fill="{col}"/></marker>')
            d.adddef(f'<marker id="tk{name}" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="12" markerHeight="12" markerUnits="userSpaceOnUse" orient="auto"><path d="M2 9 L8 1" stroke="{col}" stroke-width="1.4"/></marker>')
        d.add(f'<rect width="{W}" height="{h}" rx="16" fill="url(#bpbg)"/>')
        d.add(f'<rect x="{M}" y="{M}" width="{W-2*M}" height="{h-2*M}" fill="url(#minor)"/>')
        d.add(f'<rect x="{M}" y="{M}" width="{W-2*M}" height="{h-2*M}" fill="url(#major)"/>')
        # drawing frame with zone markers, like a real sheet
        d.add(f'<rect x="10" y="10" width="{W-20}" height="{h-20}" rx="8" fill="none" stroke="{INK}" stroke-opacity="0.35" stroke-width="1"/>')
        d.add(f'<rect x="{M}" y="{M}" width="{W-2*M}" height="{h-2*M}" fill="none" stroke="{INK}" stroke-opacity="0.85" stroke-width="1.4"/>')
        cols = 8
        for i in range(cols):
            x0 = M + i * (W - 2 * M) / cols
            xm = x0 + (W - 2 * M) / cols / 2
            if i:
                d.add(f'<path d="M{x0:.1f} 10V{M}M{x0:.1f} {h-M}V{h-10}" stroke="{INK}" stroke-opacity="0.35"/>')
            d.text(xm, 25, str(i + 1), 10.5, FAINT, 500, mono=True, anchor="middle")
            d.text(xm, h - 15.5, str(i + 1), 10.5, FAINT, 500, mono=True, anchor="middle")
        rows = max(3, round((h - 2 * M) / 220))
        for j in range(rows):
            y0 = M + j * (h - 2 * M) / rows
            ym = y0 + (h - 2 * M) / rows / 2
            if j:
                d.add(f'<path d="M10 {y0:.1f}H{M}M{W-M} {y0:.1f}H{W-10}" stroke="{INK}" stroke-opacity="0.35"/>')
            d.text(20, ym + 4, "ABCDEFGH"[j], 10.5, FAINT, 500, mono=True, anchor="middle")
            d.text(W - 20, ym + 4, "ABCDEFGH"[j], 10.5, FAINT, 500, mono=True, anchor="middle")
        # centring marks
        for x, y, dx, dy in ((W / 2, M, 0, 10), (W / 2, h - M, 0, -10), (M, h / 2, 10, 0), (W - M, h / 2, -10, 0)):
            d.add(f'<path d="M{x} {y}l{dx} {dy}" stroke="{INK}" stroke-width="1.4"/>')
        # heading
        d.text(M + 26, M + 46, f"{no}", S_HEAD, CY, 700, mono=True)
        x = M + 26 + d.measure(no, S_HEAD, 700, True) + 18
        d.text(x, M + 46, title.upper(), S_HEAD, INK, 650, mono=True, track=0.02)
        d.text(M + 26, M + 72, subtitle, S_BODY, DIM, 400, mono=True)
        d.add(f'<path d="M{M+26} {M+86}H{W-M-26}" stroke="{INK}" stroke-opacity="0.4" stroke-dasharray="2 4"/>')

    # ---- primitives ------------------------------------------------
    def t(self, x, y, s, size=S_BODY, fill=DIM, wght=400, anchor="start", track=0):
        if not s:
            return 0
        return self.d.text(x, y, s, size, fill, wght, mono=True, anchor=anchor, track=track)

    def wrap(self, s, size, maxw):
        return self.d.wrap(s, size, maxw, mono=True)

    def balloon(self, cx, cy, n, col=CY, r=14):
        self.d.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{BG2}" stroke="{col}" stroke-width="1.6"/>')
        self.t(cx, cy + 5, str(n), 14, col, 700, anchor="middle")

    def box(self, x, y, w, h, title, lines=(), n=None, col=INK, dashed=False, fill=0.05, tag=None, size=S_BODY):
        da = ' stroke-dasharray="6 5"' if dashed else ""
        self.d.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#ffffff" fill-opacity="{fill}" stroke="{col}" stroke-width="1.4"{da}/>')
        # crop marks just outside each corner
        k = 7
        for cx, cy, sx, sy in ((x, y, -1, -1), (x + w, y, 1, -1), (x, y + h, -1, 1), (x + w, y + h, 1, 1)):
            self.d.add(f'<path d="M{cx+sx*3} {cy}h{sx*k}M{cx} {cy+sy*3}v{sy*k}" stroke="{col}" stroke-opacity="0.7"/>')
        tx = x + 16 + (22 if n is not None else 0)
        if n is not None:
            self.balloon(x + 2, y + 2, n, CY if col == INK else col)
        yy = y + 27
        if title:
            self.t(tx - (22 if n is not None else 0) + (10 if n is not None else 0), yy, title, S_TITLE, col if col != INK else INK, 700, track=0.02)
            yy += 8
        if tag:
            self.t(x + w - 12, y + 25, tag, S_SMALL, FAINT, 500, anchor="end")
        out = []
        cw = self.d.measure("0", size, 400, True)
        for ln in lines:
            bullet = ln.startswith("- ")
            body = ln[2:] if bullet else ln
            lead = len(body) - len(body.lstrip(" "))
            body = body.strip()
            indent = (16 if bullet else 0) + lead * cw
            for i, part in enumerate(self.wrap(body, size, w - 32 - indent) or [""]):
                yy += size * 1.45
                if bullet and i == 0:
                    self.d.add(f'<rect x="{x+18}" y="{yy-size*0.42:.1f}" width="5" height="5" fill="{CY}"/>')
                self.t(x + 16 + indent + (16 if bullet and i else 0) * 0, yy, part, size, DIM)
                out.append(yy)
        return yy

    def line(self, pts, col=CY, arrow=True, dashed=False, start=False, sw=1.5):
        key = {CY: "c", INK: "i", G: "g", A: "a", R: "r", FAINT: "f"}[col]
        p = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        da = ' stroke-dasharray="7 5"' if dashed else ""
        me = f' marker-end="url(#ah{key})"' if arrow else ""
        ms = f' marker-start="url(#ah{key})"' if start else ""
        self.d.add(f'<path d="{p}" fill="none" stroke="{col}" stroke-width="{sw}"{da}{me}{ms}/>')

    def label(self, x, y, s, col=FAINT, anchor="middle", size=S_SMALL, bg=True, wght=500):
        w = self.d.measure(s, size, wght, True)
        lx = x - w / 2 if anchor == "middle" else (x - w if anchor == "end" else x)
        if bg:
            self.d.add(f'<rect x="{lx-5:.1f}" y="{y-size:.1f}" width="{w+10:.1f}" height="{size+7:.1f}" fill="{BG}"/>')
        self.t(x, y, s, size, col, wght, anchor=anchor)

    def dim(self, x1, x2, y, s, col=FAINT, ext=14, lx=None):
        """Dimension line: extension lines, arrows both ends, label in the middle."""
        self.d.add(f'<path d="M{x1} {y-ext}V{y+6}M{x2} {y-ext}V{y+6}" stroke="{col}" stroke-width="1"/>')
        key = {CY: "c", FAINT: "f", A: "a", G: "g", INK: "i"}[col]
        self.d.add(f'<path d="M{x1+1} {y}H{x2-1}" stroke="{col}" stroke-width="1" marker-end="url(#ah{key})" marker-start="url(#ah{key})"/>')
        self.label(lx if lx is not None else (x1 + x2) / 2, y + 4.5, s, col)

    def vdim(self, x, y1, y2, s, col=FAINT, ext=14):
        self.d.add(f'<path d="M{x-6} {y1}H{x+ext}M{x-6} {y2}H{x+ext}" stroke="{col}" stroke-width="1"/>')
        key = {CY: "c", FAINT: "f", A: "a", G: "g", INK: "i"}[col]
        self.d.add(f'<path d="M{x} {y1+1}V{y2-1}" stroke="{col}" stroke-width="1" marker-end="url(#ah{key})" marker-start="url(#ah{key})"/>')
        ym = (y1 + y2) / 2
        w = self.d.measure(s, S_SMALL, 500, True)
        self.d.add(f'<rect x="{x-8}" y="{ym-w/2-5:.1f}" width="16" height="{w+10:.1f}" fill="{BG}"/>')
        self.d.add(f'<g transform="rotate(-90 {x} {ym})">')
        self.t(x, ym + 4.5, s, S_SMALL, col, 500, anchor="middle")
        self.d.add('</g>')

    def callout(self, x, y, tx, ty, lines, col=CY, anchor="start"):
        """Leader line from a dot on the part to a note, with a shoulder."""
        sh = 16 if anchor == "start" else -16
        self.d.add(f'<circle cx="{x}" cy="{y}" r="3" fill="{col}"/>')
        self.d.add(f'<path d="M{x} {y}L{tx} {ty}h{sh}" fill="none" stroke="{col}" stroke-width="1"/>')
        for i, s in enumerate(lines):
            self.t(tx + sh + (6 if anchor == "start" else -6), ty + 4.5 + i * 18, s, S_SMALL, col if i == 0 else DIM, 600 if i == 0 else 400, anchor=anchor)

    def diamond(self, cx, cy, w, h, lines, col=INK):
        self.d.add(f'<path d="M{cx} {cy-h/2}L{cx+w/2} {cy}L{cx} {cy+h/2}L{cx-w/2} {cy}z" fill="#ffffff" fill-opacity="0.05" stroke="{col}" stroke-width="1.4"/>')
        n = len(lines)
        for i, s in enumerate(lines):
            self.t(cx, cy + 5 + (i - (n - 1) / 2) * 19, s, S_BODY if i == 0 else S_SMALL, INK if i == 0 else DIM, 700 if i == 0 else 400, anchor="middle")

    def chip(self, x, y, s, col=CY, size=S_SMALL):
        w = self.d.measure(s, size, 600, True) + 18
        self.d.add(f'<rect x="{x}" y="{y}" width="{w:.1f}" height="{size+11}" rx="2" fill="{col}" fill-opacity="0.12" stroke="{col}" stroke-opacity="0.8"/>')
        self.t(x + 9, y + size + 3.5, s, size, col, 600)
        return w

    def notes(self, x, y, w, items, head="NOTES"):
        self.t(x, y, head, S_SMALL, INK, 700, track=0.12)
        self.d.add(f'<path d="M{x} {y+7}H{x+w}" stroke="{INK}" stroke-opacity="0.4"/>')
        yy = y + 8
        for i, s in enumerate(items, 1):
            for j, part in enumerate(self.wrap(s, S_SMALL, w - 30)):
                yy += S_SMALL * 1.5
                if j == 0:
                    self.t(x, yy, f"{i}.", S_SMALL, CY, 700)
                self.t(x + 26, yy, part, S_SMALL, DIM)
        return yy

    def title_block(self, sheet, scale="NTS"):
        d, h = self.d, self.h
        bw, bh = 410, 96
        x, y = W - M - bw, h - M - bh
        d.add(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" fill="{BG2}" stroke="{INK}" stroke-width="1.4"/>')
        d.add(f'<path d="M{x} {y+40}H{x+bw}M{x} {y+68}H{x+bw}M{x+250} {y}V{y+40}M{x+102} {y+68}V{y+bh}M{x+204} {y+68}V{y+bh}M{x+306} {y+68}V{y+bh}" stroke="{INK}" stroke-opacity="0.7"/>')
        self.t(x + 12, y + 27, "CLOSER", 19, INK, 750, track=0.08)
        self.t(x + 262, y + 15, "DWG NO.", 9.5, FAINT, 500, track=0.1)
        self.t(x + 262, y + 33, self.no, 15, CY, 700)
        self.t(x + 12, y + 59, "TITLE  " + self.title.upper(), 12.5, DIM, 600)
        for i, (k, v) in enumerate((("SCALE", scale), ("SHEET", f"{sheet} OF {TOTAL}"), ("REV", VERSION), ("DRAWN", "HYDER"))):
            self.t(x + 10 + i * 102, y + 79, k, 9, FAINT, 500, track=0.1)
            self.t(x + 10 + i * 102, y + 92, v, 11.5, INK, 600)
        return x, y


# =====================================================================
def ring(s, cx, cy, rx, ry, labels, sub=None):
    """Four chips on a dashed ellipse, with arrows round it clockwise."""
    s.d.add(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" stroke="{CY}" stroke-opacity="0.65" stroke-dasharray="3 5"/>')
    pts = [(cx, cy - ry), (cx + rx, cy), (cx, cy + ry), (cx - rx, cy)]
    # arrow heads along the ring, between chips
    import math
    for k in range(4):
        a = math.radians(-45 + 90 * k)
        x, y = cx + rx * math.cos(a), cy + ry * math.sin(a)
        tx, ty = -rx * math.sin(a), ry * math.cos(a)
        n = math.hypot(tx, ty)
        s.d.add(f'<path d="M{x - 9*tx/n:.1f} {y - 9*ty/n:.1f}L{x + 1*tx/n:.1f} {y + 1*ty/n:.1f}" stroke="{CY}" stroke-width="1.5" marker-end="url(#ahc)"/>')
    for i, ((px, py), (title, note)) in enumerate(zip(pts, labels)):
        w = max(s.d.measure(title, 14, 700, True), s.d.measure(note, 11.5, 400, True)) + 24
        s.d.add(f'<rect x="{px-w/2:.1f}" y="{py-22}" width="{w:.1f}" height="44" fill="{BG2}" stroke="{CY}" stroke-width="1.4"/>')
        s.t(px, py - 3, title, 14, INK, 700, anchor="middle", track=0.04)
        s.t(px, py + 14, note, 11.5, DIM, 400, anchor="middle")
    if sub:
        for i, line in enumerate(sub):
            s.t(cx, cy - 6 + i * 18, line, 12.5 if i else 13.5, FAINT if i else CY, 600 if not i else 400, anchor="middle")
    return pts


def bp_loop():
    H = 1330
    s = Sheet(H, "BP-01", "The loop", "Give it the task. It closes it. Source: SKILL.md sections 1 to 8.",
              "Blueprint BP-01, the Closer loop. 1 Request, even one vague sentence. 2 Contract: a one-line goal and a Done means list, each line with how it will be proved, assumptions noted instead of questions. 3 Plan in small steps. 4 The cycle for each step: re-anchor on the goal, act, verify with real evidence, record. 5 Recover when a check fails: read the full error, new hypothesis, same error twice means a new idea, three strikes means re-plan or report blocked. 6 One-way doors such as deleting, force pushing, spending, sending, publishing or deploying are prepared, then asked once. 7 Verifier pass: a fresh subagent tries to break each line. 8 Done gate: every line proved and every check passing, otherwise back to the cycle. 9 Report: Done, Proof, Not done, Needs you, Later. Memory on disk: .loop/plan.md, .loop/lessons.md and local git commits, so work survives resets.")
    # row 1
    s.box(60, 150, 230, 172, "REQUEST", ['"make the homepage', 'faster"', "one sentence is", "enough"], n=1, size=13.5)
    s.line([(290, 236), (328, 236)])
    s.box(330, 150, 340, 172, "CONTRACT", ["Goal: one line", "Done means: C1 .. C6", "- each line has a proof", "- assumptions, not questions"], n=2, size=13.5)
    s.line([(670, 236), (708, 236)])
    s.box(710, 150, 330, 172, "PLAN", ["- small steps, one at a time", "- understand, change, prove", "- name early what only", "  you can give"], n=3, size=13.5)
    s.label(500, 140, "WRITTEN BEFORE ANY WORK", A, wght=600)
    # cycle
    s.line([(875, 322), (875, 360), (380, 360), (380, 378)])
    s.box(60, 380, 640, 380, "CYCLE, PER STEP", [], n=4)
    s.t(686, 405, "keeps going on its own", S_SMALL, FAINT, anchor="end")
    cx, cy = 380, 590
    pts = ring(s, cx, cy, 215, 120, [("RE-ANCHOR", "goal + contract"), ("ACT", "smallest change"),
                                     ("VERIFY", "real evidence"), ("RECORD", "step + proof")],
               sub=["repeat", "until every", "line is proved"])
    # recover
    s.box(740, 380, 300, 236, "RECOVER", ["- read the full error", "- state the cause, change", "  one thing, re-run", "- same error twice:", "  new hypothesis", "- 3 strikes: re-plan or", "  report blocked"], n=5, col=A, size=13)
    vx, vy = pts[2]
    s.line([(vx + 60, vy), (720, vy), (720, 520), (738, 520)], col=A)
    s.label(650, vy + 4.5, "FAIL", A, wght=700)
    s.line([(740, 450), (622, 450), (622, cy - 24)], col=A, dashed=True)
    s.label(680, 438, "retry", A)
    # one-way door
    s.box(740, 640, 300, 120, "ONE-WAY DOOR", ["delete, reset, force push,", "spend, send, publish, deploy", "> prepare, then ask once"], n=6, col=R, size=12.5)
    ax, ay = pts[1]
    s.line([(ax + 60, ay + 22), (ax + 60, 700), (738, 700)], col=R, dashed=True)
    # verifier, gate, report
    s.line([(150, 760), (150, 818)])
    s.label(150, 792, "ALL STEPS DONE", CY, wght=600)
    s.box(60, 820, 300, 150, "VERIFIER PASS", ["fresh subagent (or a cold", "re-read) tries to break", "each line. Skips style."], n=7, size=13)
    s.line([(360, 895), (452, 895)])
    s.diamond(550, 895, 196, 150, ["DONE GATE", "all proved?", "checks pass?"])
    s.balloon(452, 820, 8)
    s.line([(648, 895), (738, 895)], col=G)
    s.label(693, 883, "YES", G, wght=700)
    s.line([(550, 820), (550, 778)], col=A, dashed=True)
    s.label(550, 800, "NO: back to the cycle", A, wght=600)
    s.box(740, 800, 300, 196, "REPORT", ["Done: one line", "Proof: per contract line", "Not done / unverified", "Needs you: one-word", "  answers", "Later: off-goal finds"], n=9, col=G, size=13)
    # memory strip
    y = 1040
    s.d.add(f'<rect x="60" y="{y}" width="980" height="96" fill="#ffffff" fill-opacity="0.03" stroke="{INK}" stroke-opacity="0.6" stroke-dasharray="6 5"/>')
    s.t(80, y + 26, "MEMORY ON DISK", S_TITLE, INK, 700, track=0.04)
    s.t(1020, y + 26, "survives resets, compaction and new sessions", S_SMALL, FAINT, anchor="end")
    x = 80
    for txt, col in ((".loop/plan.md  goal, contract, steps, evidence", CY), (".loop/lessons.md  kept across tasks", CY), ("git: local commit per verified step", CY)):
        x += s.chip(x, y + 48, txt, col) + 14
    for px in (200, 500, 880):
        s.d.add(f'<path d="M{px} {y}V{y-14}" stroke="{FAINT}" stroke-dasharray="2 3"/>')
    s.notes(60, 1180, 560, ["The loop runs in coding agents and, in short form, in chat apps (contract, whole answer, self-check, report).",
                            "Hard gates in Claude Code: see BP-04."])
    s.title_block(1)
    return s.d


def bp_recover():
    H = 1330
    s = Sheet(H, "BP-02", "Recovery without looping", "What happens when a check fails. Source: SKILL.md section 5, loop.py fail.",
              "Blueprint BP-02, recovery. 1 A check fails. 2 Read the whole error and quote the line that matters. 3 Is it missing access, such as a 401 or a missing key? If yes, never invent or hard-code a key: ask for it, say where it goes safely, and carry on with the parts that do not need it. 4 Otherwise state the cause you believe. 5 Change one thing that tests it and run the check again. 6 Pass: record the step with its evidence. 7 Fail with the same error as last time: the idea about the cause was wrong, so form a new hypothesis and check it directly. 8 The attempt counter in loop.py fail goes 1 of 3, 2 of 3, 3 of 3. At 3 it stops: re-plan with a different approach or report blocked with what was tried. Never: rerun the same command, clear caches at random, hide a failure behind a retry or longer timeout, edit the test, or swap in fake data.")
    X = 80
    s.box(X, 150, 300, 90, "CHECK FAILS", ["test, build, page, command"], n=1, col=A, size=13)
    s.line([(X + 150, 240), (X + 150, 278)])
    s.box(X, 280, 300, 110, "READ IT ALL", ["quote the line that matters,", "not just the last line"], n=2, size=13)
    s.line([(X + 150, 390), (X + 150, 418)])
    s.diamond(X + 150, 495, 260, 150, ["MISSING ACCESS?", "401, no key,", "no permission"])
    s.balloon(X + 20, 430, 3)
    s.line([(X + 280, 495), (560, 495)], col=A)
    s.label(420, 483, "YES", A, wght=700)
    s.box(560, 430, 460, 140, "ASK, DON'T INVENT", ["- never invent or hard-code a key", "- say where it goes (.env, not committed)", "- carry on with parts that don't need it"], col=A, size=13)
    s.line([(X + 150, 570), (X + 150, 608)])
    s.label(X + 150, 592, "NO", CY, wght=700)
    s.box(X, 610, 300, 110, "STATE THE CAUSE", ['"needs Node 20; this', 'machine runs Node 18"'], n=4, size=13)
    s.line([(X + 150, 720), (X + 150, 748)])
    s.box(X, 750, 300, 110, "CHANGE ONE THING", ["that tests the cause,", "then re-run the check"], n=5, size=13)
    s.line([(X + 300, 805), (560, 805)])
    s.diamond(660, 805, 200, 130, ["RESULT?"])
    s.line([(760, 805), (838, 805)], col=G)
    s.label(800, 793, "PASS", G, wght=700)
    s.box(840, 760, 180, 90, "RECORD", ["step + evidence"], n=6, col=G, size=13)
    s.line([(660, 870), (660, 918)], col=A)
    s.label(660, 896, "FAIL", A, wght=700)
    s.box(480, 920, 360, 130, "SAME ERROR AGAIN?", ["your idea of the cause is wrong:", "new hypothesis, check it directly", "(versions, paths, env, config)"], n=7, col=A, size=13)
    s.d.add(f'<path d="M480 985H{X+150}V862" fill="none" stroke="{A}" stroke-width="1.5" stroke-dasharray="7 5" marker-end="url(#aha)"/>')
    s.label(330, 973, "new idea", A)
    # counter
    s.t(870, 945, "loop.py fail", S_SMALL, CY, 600)
    for i, (lab, col) in enumerate((("1/3", A), ("2/3", A), ("3/3", R))):
        yy = 960 + i * 34
        s.d.add(f'<rect x="870" y="{yy}" width="56" height="26" fill="{BG2}" stroke="{col}"/>')
        s.t(898, yy + 18, lab, 13, col, 700, anchor="middle")
    s.line([(926, 1037), (946, 1037), (946, 1070), (842, 1070)], col=R)
    s.box(480, 1060, 360, 64, "STOP: RE-PLAN OR REPORT BLOCKED", [], n=8, col=R)
    s.notes(X, 1100, 360, ["Rerun the same command unchanged.", "Clear caches or reinstall at random.", "Hide it with a retry or a longer timeout.", "Edit the test, or fake the data."], head="NEVER")
    s.title_block(2)
    return s.d


def bp_memory():
    H = 1120
    s = Sheet(H, "BP-03", "Resets, memory and lessons", "Long work outlives one context window. Source: SKILL.md sections 7 and 10.",
              "Blueprint BP-03, resets and memory. Session 1 works step by step and writes .loop/plan.md after every verified step, with local git commits. As the context fills, it writes a handoff instead of rushing or declaring done. After a reset or compaction, session 2 runs loop.py resume, reads lessons, checks git status, re-checks the last step marked done, then carries on from the next step without asking. Lessons saved with loop.py lesson are kept across tasks and suggested for CLAUDE.md or AGENTS.md, so the next task starts smarter.")
    # session bars
    y1, y2 = 170, 520
    for y, name, fill in ((y1, "SESSION 1", 0.82), (y2, "SESSION 2", 0.45)):
        s.t(60, y, name, S_TITLE, INK, 700, track=0.04)
        s.d.add(f'<rect x="60" y="{y+14}" width="980" height="22" fill="none" stroke="{INK}" stroke-opacity="0.7"/>')
        s.d.add(f'<rect x="60" y="{y+14}" width="{980*fill:.0f}" height="22" fill="{CY}" fill-opacity="0.18"/>')
        s.t(1040, y, f"context used {int(fill*100)}%", S_SMALL, FAINT, anchor="end")
    s.dim(60, 60 + 980 * 0.82, y1 + 60, "CONTEXT WINDOW")
    steps1 = ["S1 done", "S2 done", "S3 doing"]
    for i, t in enumerate(steps1):
        x = 70 + i * 160
        s.d.add(f'<rect x="{x}" y="{y1+90}" width="140" height="40" fill="{BG2}" stroke="{G if "done" in t else A}"/>')
        s.t(x + 70, y1 + 115, t, 13, G if "done" in t else A, 700, anchor="middle")
        s.line([(x + 70, y1 + 130), (x + 70, y1 + 176)], col=FAINT, dashed=True)
    s.box(60, y1 + 180, 460, 110, "WRITES AS IT GOES", ["- plan.md after every verified step", "- local git commit per step", "- attempts and errors, word for word"], n=1, size=13)
    s.box(580, y1 + 80, 460, 210, "CONTEXT FILLING UP", ["- write a handoff into plan.md:", "  where you are, what is next,", "  what you tried", "- never rush or declare done", "  to beat the limit", "- long logs go to a subagent"], n=2, col=A, size=13)
    # reset line
    yr = 488
    s.d.add(f'<path d="M60 {yr}H1040" stroke="{R}" stroke-width="1.6" stroke-dasharray="10 6"/>')
    s.label(550, yr + 4.5, "RESET  /  COMPACTION  /  NEW SESSION", R, wght=700)
    seq = [("loop.py resume", "goal, contract, next step"), ("read lessons.md", "known traps"), ("git status", "half-done changes"),
           ("re-check last done", "trust, but verify"), ("carry on at S3", "no 'what next?'")]
    for i, (a, b) in enumerate(seq):
        x = 60 + i * 200
        s.d.add(f'<rect x="{x}" y="{y2+60}" width="180" height="62" fill="{BG2}" stroke="{CY}" stroke-width="1.4"/>')
        s.t(x + 90, y2 + 86, a, 13, INK, 700, anchor="middle")
        s.t(x + 90, y2 + 106, b, 11.5, DIM, anchor="middle")
        s.balloon(x + 4, y2 + 62, i + 3)
        if i < 4:
            s.line([(x + 180, y2 + 91), (x + 198, y2 + 91)])
    # lessons loop
    yl = 720
    s.box(60, yl, 460, 150, "LESSONS COMPOUND", ["loop.py lesson \"tests need the dev", "server running first\"", "> .loop/lessons.md, kept across tasks", "> one line suggested for CLAUDE.md"], n=8, col=G, size=13)
    s.box(580, yl, 460, 150, "NEXT TASK STARTS SMARTER", ["resume prints the last five lessons,", "so the same trap is not hit twice"], n=9, col=G, size=13)
    s.line([(520, yl + 75), (578, yl + 75)], col=G)
    s.d.add(f'<path d="M350 {yl}V{y2+124}" fill="none" stroke="{G}" stroke-width="1.5" stroke-dasharray="7 5" marker-end="url(#ahg)"/>')
    s.label(350, yl - 30, "read back on every resume", G, wght=600)
    s.notes(60, 920, 520, ["plan.md is plain Markdown the person can read on GitHub or a phone.",
                           "Without scripts, the same headings go in PLAN.md by hand."])
    s.title_block(3)
    return s.d


def bp_gates():
    H = 1330
    s = Sheet(H, "BP-04", "Hard gates in Claude Code", "Rules are requests; hooks are enforcement. Source: done_gate.py, guard.py, loop.py.",
              "Blueprint BP-04, hard gates. Left, the done gate, a Stop hook: when Claude tries to end its turn, if there is no active loop it lets it stop. If there is an open blocker for the person it lets it stop. If any line is unproved, a step is open or no verifier pass has passed, it blocks. Then it runs each declared check command, only for loops created on this machine, and blocks with the end of the output if any fail. After three blocks in a row it lets the stop through and tells Claude not to claim done. Right, the guard, a PreToolUse hook on Bash: machine-wrecking commands such as rm -rf on root or home, mkfs or dd onto a disk are denied; one-way doors such as git reset --hard, force push, database resets, publishing and production deploys ask the person, or are denied in unattended mode; everything else runs untouched. A third hook, on session start and compaction, prints an active loop back into context.")
    L = 60
    s.t(L, 150, "A  DONE GATE", S_TITLE, CY, 700, track=0.04)
    s.t(L, 170, "Stop hook  >  scripts/done_gate.py", S_SMALL, FAINT)
    s.box(L, 190, 440, 66, "CLAUDE TRIES TO STOP", [], n=1, size=13)
    qs = [("ACTIVE .loop/ HERE?", "no", "stop allowed", G), ("OPEN BLOCKER FOR YOU?", "yes", "stop allowed", G),
          ("ALL PROVED + VERIFIER PASS?", "no", "BLOCK: list gaps", A), ("CHECK COMMANDS PASS?", "no", "BLOCK: show output", A)]
    y = 290
    for i, (q, ans, out, col) in enumerate(qs):
        s.line([(L + 150, y - 34 if i == 0 else y - 30), (L + 150, y - 2)])
        s.d.add(f'<path d="M{L+150} {y}L{L+290} {y+38}L{L+150} {y+76}L{L+10} {y+38}z" fill="#ffffff" fill-opacity="0.05" stroke="{INK}" stroke-width="1.4"/>')
        s.t(L + 150, y + 43, q, 11.5, INK, 700, anchor="middle")
        s.line([(L + 290, y + 38), (L + 318, y + 38)], col=col)
        s.label(L + 304, y + 28, ans.upper(), col, size=10.5, wght=700)
        w = s.chip(L + 320, y + 26, out, col)
        y += 108
    s.line([(L + 150, y - 32), (L + 150, y - 2)], col=G)
    s.box(L, y, 440, 60, "ALL GREEN: STOP ALLOWED", [], col=G, size=13)
    s.box(L, y + 90, 440, 120, "SAFETY VALVES", ["- 3 blocks in a row: let go, \"do not claim done\"", "- checks run only for loops made here", "- CLOSER_GATE=off for one session"], size=12.5, dashed=True)
    # right: guard
    R0 = 580
    s.t(R0, 150, "B  GUARD", S_TITLE, CY, 700, track=0.04)
    s.t(R0, 170, "PreToolUse on Bash  >  scripts/guard.py", S_SMALL, FAINT)
    s.box(R0, 190, 460, 66, "CLAUDE IS ABOUT TO RUN A COMMAND", [], n=2, size=13)
    s.line([(R0 + 230, 256), (R0 + 230, 290)])
    s.diamond(R0 + 230, 360, 300, 136, ["WHAT KIND?", "split on && ; | and bash -c"])
    rows = [("DENY", R, ["rm -rf /  ~  $HOME", "mkfs, dd onto a disk"]),
            ("ASK", A, ["git reset --hard, clean -f,", "force push, any push,", "db reset / drop, publish,", "release, prod deploy"]),
            ("RUN", G, ["everything else: tests,", "builds, rm -rf node_modules"])]
    y = 470
    for lab, col, lines in rows:
        s.line([(R0 + 230, 428), (R0 + 230, 448), (R0 + 40, 448), (R0 + 40, y)], col=col) if lab == "DENY" else None
        s.box(R0, y, 460, 44 + 20 * len(lines), lab, lines, col=col, size=12.5)
        y += 64 + 20 * len(lines)
    s.line([(R0 + 230, 428), (R0 + 230, 468)], col=CY)
    s.box(R0, y + 10, 460, 120, "UNATTENDED RUNS", ["CLOSER_GUARD_MODE=deny: asks become", "denies, so nothing stalls on a prompt;", "the step goes under Needs you"], size=12.5, dashed=True)
    s.notes(60, 1060, 500, ["Benchmark from the pain-point research: a long CLAUDE.md still said done on failing tests in 6 of 8 runs; a Stop hook that ran the tests cut it to 0 of 8."], head="WHY")
    s.notes(580, 1060, 460, ["SessionStart hook > loop.py session-start: on start, resume or compaction an active loop is printed back into context, word for word."], head="C  RELOAD")
    s.title_block(4)
    return s.d



def bp_v12():
    H = 1320
    s = Sheet(H, "BP-05", "The 1.2 loop",
              "Preflight, heartbeat, hard stop, independent checker. Source: SKILL.md sections 12 to 14.",
              "Blueprint 5, the Closer 1.2 loop. First the 4-condition preflight: if the task is a one-off, has no automated check, has no budget, or the agent cannot run the code, do not schedule a loop. A scheduled wake runs loop.py heartbeat and resumes from .loop/plan.md; it never starts over. Each work round is ticked against a round, time, token or cost cap. When a cap is hit the loop stops as stopped: budget and writes a handover. Before done, an independent checker sees only the goal, the contract, the evidence and the diff, not the maker's reasoning; declared check commands are the offline fallback. The done gate runs those checks and blocks a self-graded review.")
    L, Rw = 60, 580
    s.box(L, 160, 980, 120, "1  SHOULD THIS BE A LOOP?",
          ["loop.py preflight: the task repeats, verification is automated,",
           "the budget can absorb the waste, and the agent can run the code.",
           "Miss one: do not schedule it. A one-off stays a single supervised pass."],
          n=1, size=13)
    s.box(L, 330, 440, 90, "FAIL: DO NOT SCHEDULE",
          ["architecture, auth, payments, or any",
           "task where done is a feeling"],
          col=R, size=13)
    s.line([(L + 180, 280), (L + 180, 330)], col=R)
    s.label(L + 180, 308, "no", col=R)
    s.line([(800, 280), (800, 330)], col=G)
    s.label(800, 308, "yes", col=G)
    s.box(Rw, 330, 460, 90, "GET ONE MANUAL RUN RELIABLE",
          ["then schedule it; never skip this step"],
          col=G, size=13)

    s.box(L, 470, 460, 140, "2  HEARTBEAT",
          ["cron, CI, /loop or /goal wakes it",
           "loop.py heartbeat --tick",
           "resumes .loop/plan.md; never init"], n=2, size=13)
    s.box(Rw, 470, 460, 140, "3  ACT, VERIFY, RECORD",
          ["re-anchor, smallest change, evidence",
           "loop.py tick counts the round",
           "spend tokens or cost if you know them"], n=3, size=13)
    s.line([(800, 420), (800, 445), (L + 230, 445), (L + 230, 470)], col=G)
    s.line([(L + 230, 610), (L + 230, 640), (Rw + 230, 640), (Rw + 230, 610)], col=CY, start=True)

    s.diamond(520, 740, 360, 120, ["BUDGET USED UP?", "rounds, minutes, tokens, cost"])
    s.line([(520, 640), (520, 680)], col=CY)

    s.box(L, 850, 440, 130, "STOPPED: BUDGET",
          ["write .loop/handover.md",
           "what is proved, what is left, next",
           "do not claim done; do not init"], n=4, col=A, size=13)
    s.line([(370, 740), (L + 220, 740), (L + 220, 850)], col=A)
    s.label(L + 150, 800, "yes", col=A)

    s.box(Rw, 850, 460, 150, "4  INDEPENDENT CHECKER",
          ["loop.py checker-pack: goal, contract,",
           "evidence and diff only; no reasoning",
           "subagent or other model, or --via script",
           "after declared checks pass"], n=5, col=CY, size=13)
    s.line([(670, 740), (Rw + 230, 740), (Rw + 230, 850)], col=G)
    s.label(Rw + 350, 800, "no, still inside the cap", col=G)

    s.box(L, 1040, 980, 110, "5  DONE GATE",
          ["Stop hook runs done_gate.py: unproved lines, open steps, a self-graded review,",
           "or a failing check command all send the agent back. Checks pass and the checker",
           "is independent: the stop is allowed. A used-up budget is a clean stop, not a trap."],
          n=6, size=13)
    s.line([(Rw + 230, 1000), (Rw + 230, 1040)], col=CY)

    s.notes(60, 1170, 520, [
        "Recipes: skills/closer/references/heartbeat.md and templates/closer-heartbeat.yml.",
        "Parallel loops: one git worktree, one .loop/, one budget. Unattended: CLOSER_GUARD_MODE=deny.",
        "The maker typing review pass is not enough. Offline: check-cmd, then review pass --via script.",
    ], head="NOTES")
    s.title_block(5)
    return s.d


ALL = dict(loop=bp_loop, recover=bp_recover, memory=bp_memory, gates=bp_gates, v12=bp_v12)

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    only = sys.argv[1:]
    for name, fn in ALL.items():
        if only and name not in only:
            continue
        svg = fn().render()
        p = os.path.join(OUT, f"bp-{name}.svg")
        with open(p, "w") as fh:
            fh.write(svg)
        print(f"{p}  {len(svg)//1024} KB")
