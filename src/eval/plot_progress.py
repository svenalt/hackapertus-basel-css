#!/usr/bin/env python3
"""Progress curve for the presentation: share of test cases passed, per bot version.

Reads src/eval/history.csv (one row per scored run; the latest row wins when a
version was scored more than once) and writes a self-contained SVG, standard library only.

  python3 src/eval/plot_progress.py                      # -> docs/progress.svg
  python3 src/eval/plot_progress.py --out slides/progress.svg --history other.csv

Lines: the official score (CSS test set Q01-Q10 + CSS sample bill B01-B02) and our
extended set (E01-E28). Colours: reference palette slots 1 (blue) and 2 (orange),
validated for colour-vision deficiency as an adjacent pair; identity is also given
by the legend and the direct labels.
"""

from __future__ import annotations

import argparse
import csv
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

SURFACE, TEXT, TEXT_2, GRID = "#ffffff", "#191919", "#666666", "#e5e5e5"
SERIES = [  # (history columns, legend name, colour)
    (("official_passed", "official_cases"), "Official: CSS test set + sample bill", "#257de0"),
    (("extended_passed", "extended_cases"), "Extended: team test set", "#f47230"),
]
W, H = 960, 540
LEFT, RIGHT, TOP, BOTTOM = 72, 200, 112, 96


def load_versions(history: Path) -> list[dict]:
    # The curve compares versions on the same text test sets; audio runs (official questions
    # only, no bills or extended cases) stay in history.csv but are reported separately.
    rows = [r for r in csv.DictReader(history.open()) if r.get("mode", "text") == "text"]
    latest: dict[str, dict] = {}
    for r in rows:  # file order = scoring order: a later rescore replaces an earlier one
        latest[r["label"] or r["run_dir"]] = r
    return sorted(latest.values(), key=lambda r: (r["run_datetime"] or r["eval_datetime"]))


def pct(row: dict, cols: tuple[str, str]) -> float | None:
    passed, cases = row.get(cols[0], ""), row.get(cols[1], "")
    if not cases or int(cases) == 0 or passed == "":
        return None
    return 100 * int(passed) / int(cases)


def render(versions: list[dict], title: str) -> str:
    pw, ph = W - LEFT - RIGHT, H - TOP - BOTTOM
    n = len(versions)
    xs = [LEFT + (pw * (i + 0.5) / n) for i in range(n)]

    def y(v: float) -> float:
        return TOP + ph * (1 - v / 100)

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'font-family="Inter, Helvetica, Arial, sans-serif" role="img" aria-labelledby="t d">',
           f'<title id="t">{escape(title)}</title>',
           f'<desc id="d">Share of test cases passed per bot version. '
           + escape("; ".join(f"{v['label']}: " + ", ".join(
               f"{name} {pct(v, cols):.0f}%" for cols, name, _ in SERIES if pct(v, cols) is not None) for v in versions))
           + '</desc>',
           f'<rect width="{W}" height="{H}" fill="{SURFACE}"/>',
           f'<text x="{LEFT}" y="40" font-size="22" font-weight="600" fill="{TEXT}">{escape(title)}</text>',
           f'<text x="{LEFT}" y="64" font-size="14" fill="{TEXT_2}">Share of test cases passing all checks, per version '
           f'(text mode; judge: {escape(versions[-1]["judge"] if versions else "")})</text>']

    # legend (always present for 2 series)
    lx = LEFT
    for _, name, colour in SERIES:
        out.append(f'<circle cx="{lx + 6}" cy="88" r="5" fill="{colour}"/>'
                   f'<text x="{lx + 18}" y="93" font-size="13" fill="{TEXT}">{escape(name)}</text>')
        lx += 22 + 7.2 * len(name) + 24

    # grid + y axis
    for v in (0, 25, 50, 75, 100):
        out.append(f'<line x1="{LEFT}" x2="{LEFT + pw}" y1="{y(v)}" y2="{y(v)}" stroke="{GRID}" stroke-width="1"/>'
                   f'<text x="{LEFT - 10}" y="{y(v) + 4}" font-size="12" fill="{TEXT_2}" text-anchor="end">{v}%</text>')

    # x labels: short version name, detail in brackets on a second line
    for x, v in zip(xs, versions):
        label = v["label"] or v["run_dir"]
        short, _, detail = label.partition(" (")
        out.append(f'<text x="{x}" y="{TOP + ph + 24}" font-size="13" font-weight="600" fill="{TEXT}" '
                   f'text-anchor="middle">{escape(short)}</text>')
        if detail:
            out.append(f'<text x="{x}" y="{TOP + ph + 42}" font-size="11" fill="{TEXT_2}" '
                       f'text-anchor="middle">{escape(detail.rstrip(")"))}</text>')
        out.append(f'<text x="{x}" y="{TOP + ph + 58}" font-size="11" fill="{TEXT_2}" '
                   f'text-anchor="middle">{escape(v["run_datetime"] or v["eval_datetime"])}</text>')

    # series: 2px lines, 8px markers with a 2px surface ring, direct labels at the last point
    end_labels = []  # (y of the point, value, row, cols, name, x), placed after the lines
    for cols, name, colour in SERIES:
        pts = [(x, pct(v, cols), v, cols) for x, v in zip(xs, versions)]
        pts = [p for p in pts if p[1] is not None]
        if not pts:
            continue
        if len(pts) > 1:
            d = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y(val):.1f}" for i, (x, val, _, _) in enumerate(pts))
            out.append(f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="2" stroke-linejoin="round"/>')
        for x, val, v, c in pts:
            tip = f"{name} - {v['label']}: {v[c[0]]}/{v[c[1]]} cases ({val:.0f}%)"
            out.append(f'<g><title>{escape(tip)}</title>'
                       f'<circle cx="{x:.1f}" cy="{y(val):.1f}" r="12" fill="transparent"/>'
                       f'<circle cx="{x:.1f}" cy="{y(val):.1f}" r="6" fill="{colour}" stroke="{SURFACE}" stroke-width="2"/></g>')
        x, val, v, c = pts[-1]
        end_labels.append([y(val), val, v, c, name, x])

    # direct labels: keep at least 34px apart vertically so close values don't collide
    end_labels.sort(key=lambda e: e[0])
    for i in range(1, len(end_labels)):
        end_labels[i][0] = max(end_labels[i][0], end_labels[i - 1][0] + 34)
    for ly, val, v, c, name, x in end_labels:
        out.append(f'<text x="{x + 16:.1f}" y="{ly - 2:.1f}" font-size="13" font-weight="600" fill="{TEXT}">'
                   f'{val:.0f}%</text>'
                   f'<text x="{x + 16:.1f}" y="{ly + 14:.1f}" font-size="11" fill="{TEXT_2}">'
                   f'{v[c[0]]}/{v[c[1]]} {escape(name.split(":")[0].lower())}</text>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--history", default=str(HERE / "history.csv"))
    ap.add_argument("--out", default=str(REPO / "docs" / "progress.svg"))
    ap.add_argument("--title", default="Voicebot evaluation progress")
    args = ap.parse_args()
    versions = load_versions(Path(args.history))
    if not versions:
        raise SystemExit(f"No scored runs in {args.history} yet.")
    Path(args.out).write_text(render(versions, args.title))
    print(f"{len(versions)} versions -> {args.out}")


if __name__ == "__main__":
    main()
