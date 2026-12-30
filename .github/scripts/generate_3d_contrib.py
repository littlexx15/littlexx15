#!/usr/bin/env python3
"""
Generate a cozy pastel 3D isometric contribution garden SVG (light & dark themes)
for littlexx15's GitHub Profile README.

Uses only Python standard library so GitHub Actions runs cleanly with zero dependencies.
Supports:
  1. Local JSON file (--input path/to/contrib.json)
  2. GitHub GraphQL API via GITHUB_TOKEN
  3. Public GitHub contributions HTML fallback (no token required)
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import re
import urllib.request
from pathlib import Path
from typing import Any


THEMES = {
    "light": {
        "bg_start": "#FFFBF5",
        "bg_end": "#FFF5EC",
        "border": "#EFE2D3",
        "grid_dot": "#EBDCCB",
        "title": "#2E2938",
        "subtitle": "#7A7188",
        "pill_bg": "#FFFFFF",
        "pill_border": "#F0E2D2",
        "pill_text": "#4C4459",
        "pill_accent": "#FF846B",
        "base_top": "#F7EFE6",
        "base_left": "#EADCCD",
        "base_right": "#DFCEBC",
        "base_shadow": "#E8D8C8",
        # (top, left, right) for levels 0..4
        "levels": [
            ("#F8F1E8", "#ECE0D1", "#E2D3C1"),  # 0: warm sand tile
            ("#B8F0DC", "#8EDCC2", "#72C7AC"),  # 1: soft mint
            ("#6EDBC3", "#49BEA6", "#37A38D"),  # 2: fresh matcha-teal
            ("#FFB88C", "#F09665", "#DB7C4B"),  # 3: warm apricot peach
            ("#FF8383", "#EB6363", "#D14B4B"),  # 4: coral berry peak
        ],
        "cat_body": "#FFFFFF",
        "cat_stroke": "#564D63",
        "cat_ear": "#FFB7B2",
        "cat_cheek": "#FFD1CC",
        "sparkle": "#FFB84D",
        "legend_text": "#8B8199",
    },
    "dark": {
        "bg_start": "#1E1B26",
        "bg_end": "#252131",
        "border": "#363047",
        "grid_dot": "#302A40",
        "title": "#F9F4EE",
        "subtitle": "#ADA4BE",
        "pill_bg": "#2A2538",
        "pill_border": "#3E3752",
        "pill_text": "#EAE3F5",
        "pill_accent": "#FF9882",
        "base_top": "#2B2638",
        "base_left": "#221E2E",
        "base_right": "#1A1624",
        "base_shadow": "#120F1A",
        "levels": [
            ("#2E293D", "#252032", "#1E1A29"),  # 0
            ("#457B72", "#35635B", "#2A5049"),  # 1
            ("#56B8A5", "#419A89", "#327D6F"),  # 2
            ("#F2A679", "#D88759", "#BA6D43"),  # 3
            ("#FF7E8A", "#DF5F6B", "#BE4954"),  # 4
        ],
        "cat_body": "#FFF7F0",
        "cat_stroke": "#3E354D",
        "cat_ear": "#FFA6A6",
        "cat_cheek": "#FFB8B8",
        "sparkle": "#FFD166",
        "legend_text": "#9E94B0",
    },
}


def fetch_from_graphql(username: str, token: str) -> dict[str, Any]:
    query = """
    query($login: String!) {
      user(login: $login) {
        repositories(privacy: PUBLIC) { totalCount }
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                contributionCount
                date
                weekday
              }
            }
          }
        }
      }
    }
    """
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "littlexx15-3d-contrib-garden",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    if "errors" in raw:
        raise RuntimeError(f"GraphQL errors: {raw['errors']}")
    user = raw["data"]["user"]
    cal = user["contributionsCollection"]["contributionCalendar"]
    return {
        "total": cal["totalContributions"],
        "public_repos": user["repositories"]["totalCount"],
        "weeks": cal["weeks"],
    }


def fetch_from_public_html(username: str) -> dict[str, Any]:
    url = f"https://github.com/users/{username}/contributions"
    req = urllib.request.Request(url, headers={"User-Agent": "littlexx15-3d-contrib-garden"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        html = resp.read().decode("utf-8", errors="ignore")

    # Parse cells with data-date and data-level, plus tooltip counts if present
    cell_pattern = re.compile(
        r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d)"'
    )
    count_map = {"0": 0, "1": 1, "2": 3, "3": 6, "4": 12}
    days_by_date: dict[str, int] = {}
    for date_str, level_str in cell_pattern.findall(html):
        days_by_date[date_str] = count_map.get(level_str, 0)

    # Try parsing exact total from heading
    total_match = re.search(r"([\d,]+)\s+contributions?\s+in\s+the\s+last\s+year", html)
    total = int(total_match.group(1).replace(",", "")) if total_match else sum(days_by_date.values())

    sorted_dates = sorted(days_by_date.keys())
    weeks: list[dict[str, Any]] = []
    current_week: list[dict[str, Any]] = []
    for ds in sorted_dates:
        dt = datetime.date.fromisoformat(ds)
        # GitHub weekday: 0=Sunday .. 6=Saturday
        gh_wd = (dt.weekday() + 1) % 7
        if gh_wd == 0 and current_week:
            weeks.append({"contributionDays": current_week})
            current_week = []
        current_week.append(
            {"date": ds, "contributionCount": days_by_date[ds], "weekday": gh_wd}
        )
    if current_week:
        weeks.append({"contributionDays": current_week})

    return {"total": total, "public_repos": None, "weeks": weeks}


def load_from_json(path: Path) -> dict[str, Any]:
    raw_bytes = path.read_bytes()
    if raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw_bytes.decode("utf-16")
    else:
        text = raw_bytes.decode("utf-8-sig")
    data = json.loads(text)
    user = data["data"]["user"]
    cal = user["contributionsCollection"]["contributionCalendar"]
    return {
        "total": cal["totalContributions"],
        "public_repos": user.get("repositories", {}).get("totalCount"),
        "weeks": cal["weeks"],
    }


def classify_level(count: int, max_count: int) -> int:
    if count <= 0:
        return 0
    if max_count <= 4:
        return min(4, count)
    if count <= 2:
        return 1
    if count <= 5:
        return 2
    if count <= 10:
        return 3
    return 4


def calc_height(count: int, max_count: int) -> float:
    if count <= 0:
        return 3.5
    # Smooth logarithmic curve so 1-commit blocks are clearly visible and peaks soar gracefully
    norm = math.log1p(count) / math.log1p(max(max_count, 5))
    return round(10.0 + norm * 46.0, 2)


def iso_cube_svg(
    cx: float,
    cy: float,
    hw: float,
    hh: float,
    h: float,
    colors: tuple[str, str, str],
    stroke_color: str,
    delay_s: float = 0.0,
    is_peak: bool = False,
) -> str:
    top_c, left_c, right_c = colors
    # Top diamond shifted up by h
    tx, ty = cx, cy - h
    top_pts = f"{tx:.1f},{ty - hh:.1f} {tx + hw:.1f},{ty:.1f} {tx:.1f},{ty + hh:.1f} {tx - hw:.1f},{ty:.1f}"
    left_pts = f"{tx - hw:.1f},{ty:.1f} {tx:.1f},{ty + hh:.1f} {cx:.1f},{cy + hh:.1f} {cx - hw:.1f},{cy:.1f}"
    right_pts = f"{tx + hw:.1f},{ty:.1f} {tx:.1f},{ty + hh:.1f} {cx:.1f},{cy + hh:.1f} {cx + hw:.1f},{cy:.1f}"

    cls = ' class="pillar"' if h > 5 else ""
    style = f' style="animation-delay:{delay_s:.2f}s"' if h > 5 else ""
    parts = [
        f'<g{cls}{style}>',
        f'<polygon points="{left_pts}" fill="{left_c}" stroke="{stroke_color}" stroke-width="0.35" stroke-linejoin="round"/>',
        f'<polygon points="{right_pts}" fill="{right_c}" stroke="{stroke_color}" stroke-width="0.35" stroke-linejoin="round"/>',
        f'<polygon points="{top_pts}" fill="{top_c}" stroke="{stroke_color}" stroke-width="0.35" stroke-linejoin="round"/>',
    ]
    if is_peak:
        # Little floating golden star above the highest peak
        sx, sy = tx, ty - hh - 9.5
        parts.append(
            f'<g class="float-star">'
            f'<path d="M {sx:.1f} {sy - 5:.1f} L {sx + 1.5:.1f} {sy - 1.5:.1f} L {sx + 5:.1f} {sy:.1f} '
            f'L {sx + 1.5:.1f} {sy + 1.5:.1f} L {sx:.1f} {sy + 5:.1f} L {sx - 1.5:.1f} {sy + 1.5:.1f} '
            f'L {sx - 5:.1f} {sy:.1f} L {sx - 1.5:.1f} {sy - 1.5:.1f} Z" fill="#FFD166" stroke="#FF9F43" stroke-width="0.7"/>'
            f"</g>"
        )
    parts.append("</g>")
    return "".join(parts)


def render_svg(contrib: dict[str, Any], theme_name: str, username: str) -> str:
    t = THEMES[theme_name]
    weeks = contrib["weeks"][-52:]  # Keep last 52 weeks for crisp symmetry
    all_days = [d for w in weeks for d in w["contributionDays"]]
    total = contrib["total"]
    active_days = sum(1 for d in all_days if d["contributionCount"] > 0)
    max_day = max((d["contributionCount"] for d in all_days), default=0)

    # Find the exact peak day (latest occurrence if tied)
    peak_key = None
    for wi, w in enumerate(weeks):
        for d in w["contributionDays"]:
            if d["contributionCount"] == max_day and max_day > 0:
                peak_key = (wi, d["weekday"])

    # SVG canvas dimensions
    W, H = 880, 348

    # Isometric grid geometry (52 cols x 7 rows)
    # Tilted isometric diamond: col goes right-down, row goes left-down
    dx = 6.95  # horizontal step per col/row
    dy = 3.45  # vertical step per col/row
    hw = 6.25  # cube half-width
    hh = 3.15  # cube half-height

    n_cols = len(weeks)
    n_rows = 7

    # Center the isometric board horizontally and vertically with generous margins
    origin_x = W * 0.5 - (n_cols - n_rows) * dx * 0.5 + 14
    origin_y = 114.0

    def project(col: float, row: float) -> tuple[float, float]:
        return (origin_x + (col - row) * dx, origin_y + (col + row) * dy)

    # Desk platform base polygon (slightly padded around the 52x7 grid)
    p_top = project(-1.2, -1.2)
    p_right = project(n_cols + 0.2, -1.2)
    p_bottom = project(n_cols + 0.2, n_rows + 0.2)
    p_left = project(-1.2, n_rows + 0.2)
    plat_h = 11.0

    base_top_pts = f"{p_top[0]:.1f},{p_top[1]:.1f} {p_right[0]:.1f},{p_right[1]:.1f} {p_bottom[0]:.1f},{p_bottom[1]:.1f} {p_left[0]:.1f},{p_left[1]:.1f}"
    base_left_pts = f"{p_left[0]:.1f},{p_left[1]:.1f} {p_bottom[0]:.1f},{p_bottom[1]:.1f} {p_bottom[0]:.1f},{p_bottom[1] + plat_h:.1f} {p_left[0]:.1f},{p_left[1] + plat_h:.1f}"
    base_right_pts = f"{p_right[0]:.1f},{p_right[1]:.1f} {p_bottom[0]:.1f},{p_bottom[1]:.1f} {p_bottom[0]:.1f},{p_bottom[1] + plat_h:.1f} {p_right[0]:.1f},{p_right[1] + plat_h:.1f}"
    shadow_pts = f"{p_top[0]:.1f},{p_top[1] + plat_h + 7:.1f} {p_right[0]:.1f},{p_right[1] + plat_h + 7:.1f} {p_bottom[0]:.1f},{p_bottom[1] + plat_h + 9:.1f} {p_left[0]:.1f},{p_left[1] + plat_h + 7:.1f}"

    # Build cubes in painter's order: increasing (col + row), then col
    cubes: list[str] = []
    grid_lookup: dict[tuple[int, int], int] = {}
    for wi, w in enumerate(weeks):
        for d in w["contributionDays"]:
            grid_lookup[(wi, d["weekday"])] = d["contributionCount"]

    stroke_c = "rgba(46,41,56,0.08)" if theme_name == "light" else "rgba(0,0,0,0.22)"
    for diag in range(n_cols + n_rows - 1):
        for wi in range(n_cols):
            row = diag - wi
            if 0 <= row < n_rows:
                cnt = grid_lookup.get((wi, row), 0)
                lvl = classify_level(cnt, max_day)
                h = calc_height(cnt, max_day)
                cx, cy = project(wi, row)
                delay = (wi / max(n_cols, 1)) * 1.1
                cubes.append(
                    iso_cube_svg(
                        cx,
                        cy,
                        hw,
                        hh,
                        h,
                        t["levels"][lvl],
                        stroke_c,
                        delay_s=delay,
                        is_peak=(peak_key == (wi, row)),
                    )
                )

    # Month labels along the upper-right edge of the isometric board
    month_labels: list[str] = []
    seen_months: set[tuple[int, int]] = set()
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    for wi, w in enumerate(weeks):
        if not w["contributionDays"]:
            continue
        first_date = w["contributionDays"][0]["date"]
        yr, mo, _ = map(int, first_date.split("-"))
        if (yr, mo) not in seen_months and wi % 4 == 0:
            seen_months.add((yr, mo))
            mx, my = project(wi, -3.6)
            month_labels.append(
                f'<text x="{mx:.1f}" y="{my:.1f}" fill="{t["legend_text"]}" font-size="9.5" '
                f'font-weight="600" text-anchor="middle" opacity="0.85">{month_names[mo - 1]}</text>'
            )

    # Tiny cozy Mochi Cat resting at bottom-left corner of the desk card
    cat_x, cat_y = 66, 286

    # Legend swatches
    legend_items: list[str] = []
    lx = 696
    for i in range(5):
        c_top = t["levels"][i][0]
        legend_items.append(
            f'<rect x="{lx + i * 18}" y="314" width="12" height="12" rx="3.5" fill="{c_top}" stroke="{t["border"]}" stroke-width="0.8"/>'
        )

    updated_str = datetime.date.today().isoformat()
    font_sans = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif"

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{username} 3D Contribution Garden">
  <defs>
    <linearGradient id="cardBg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{t['bg_start']}"/>
      <stop offset="100%" stop-color="{t['bg_end']}"/>
    </linearGradient>
    <pattern id="dotGrid" width="22" height="22" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1.15" fill="{t['grid_dot']}" opacity="0.65"/>
    </pattern>
    <filter id="softBlur" x="-10%" y="-10%" width="120%" height="120%">
      <feGaussianBlur stdDeviation="4.5"/>
    </filter>
  </defs>

  <style>
    text {{ font-family: {font_sans}; }}
    .pillar {{
      animation: gentleBreathe 5.5s ease-in-out infinite;
    }}
    @keyframes gentleBreathe {{
      0%, 100% {{ transform: translateY(0px); }}
      50% {{ transform: translateY(-1.6px); }}
    }}
    .float-star {{
      animation: starBob 2.6s ease-in-out infinite;
    }}
    @keyframes starBob {{
      0%, 100% {{ transform: translateY(0px); opacity: 0.95; }}
      50% {{ transform: translateY(-3.5px); opacity: 1; }}
    }}
    .cat-blink {{
      transform-origin: {cat_x}px {cat_y + 2}px;
      animation: blink 4.8s ease-in-out infinite;
    }}
    @keyframes blink {{
      0%, 44%, 48%, 100% {{ transform: scaleY(1); }}
      46% {{ transform: scaleY(0.12); }}
    }}
  </style>

  <!-- Card frame -->
  <rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="20" fill="url(#cardBg)" stroke="{t['border']}" stroke-width="1.5"/>
  <rect x="2" y="2" width="{W - 4}" height="{H - 4}" rx="19" fill="url(#dotGrid)"/>

  <!-- Header left -->
  <g transform="translate(26, 24)">
    <rect x="0" y="0" width="28" height="28" rx="9" fill="{t['levels'][2][0]}" opacity="0.28"/>
    <path d="M14 6 L21 10 L14 14 L7 10 Z" fill="{t['levels'][2][0]}"/>
    <path d="M7 10 L14 14 L14 22 L7 18 Z" fill="{t['levels'][2][1]}"/>
    <path d="M21 10 L14 14 L14 22 L21 18 Z" fill="{t['levels'][2][2]}"/>
    <text x="38" y="19.5" fill="{t['title']}" font-size="15.5" font-weight="700">立体创作城邦</text>
  </g>

  <!-- Header right stat pills -->
  <g transform="translate(490, 22)">
    <rect x="0" y="0" width="118" height="32" rx="16" fill="{t['pill_bg']}" stroke="{t['pill_border']}" stroke-width="1.2"/>
    <circle cx="16" cy="16" r="4" fill="{t['levels'][2][0]}"/>
    <text x="27" y="20" fill="{t['pill_text']}" font-size="12" font-weight="700">{total} <tspan font-weight="500" fill="{t['subtitle']}">commits</tspan></text>

    <rect x="128" y="0" width="116" height="32" rx="16" fill="{t['pill_bg']}" stroke="{t['pill_border']}" stroke-width="1.2"/>
    <circle cx="144" cy="16" r="4" fill="{t['levels'][3][0]}"/>
    <text x="155" y="20" fill="{t['pill_text']}" font-size="12" font-weight="700">{active_days} <tspan font-weight="500" fill="{t['subtitle']}">active days</tspan></text>

    <rect x="254" y="0" width="110" height="32" rx="16" fill="{t['pill_bg']}" stroke="{t['pill_border']}" stroke-width="1.2"/>
    <circle cx="270" cy="16" r="4" fill="{t['levels'][4][0]}"/>
    <text x="281" y="20" fill="{t['pill_text']}" font-size="12" font-weight="700">Peak {max_day}</text>
  </g>

  <!-- Isometric platform shadow -->
  <polygon points="{shadow_pts}" fill="{t['base_shadow']}" opacity="0.55" filter="url(#softBlur)"/>

  <!-- Isometric platform base -->
  <polygon points="{base_left_pts}" fill="{t['base_left']}"/>
  <polygon points="{base_right_pts}" fill="{t['base_right']}"/>
  <polygon points="{base_top_pts}" fill="{t['base_top']}" stroke="{t['border']}" stroke-width="0.9"/>

  <!-- Month labels -->
  <g>{"".join(month_labels)}</g>

  <!-- 3D Contribution pillars -->
  <g>{"".join(cubes)}</g>

  <!-- Cute Mochi Cat mascot resting on bottom-left -->
  <g transform="translate({cat_x}, {cat_y})">
    <ellipse cx="0" cy="21" rx="22" ry="6" fill="{t['base_shadow']}" opacity="0.5"/>
    <!-- Ears -->
    <path d="M-15 -6 L-18 -19 L-6 -12 Z" fill="{t['cat_body']}" stroke="{t['cat_stroke']}" stroke-width="1.6" stroke-linejoin="round"/>
    <path d="M15 -6 L18 -19 L6 -12 Z" fill="{t['cat_body']}" stroke="{t['cat_stroke']}" stroke-width="1.6" stroke-linejoin="round"/>
    <path d="M-13.5 -9 L-15 -15 L-9 -11.5 Z" fill="{t['cat_ear']}"/>
    <path d="M13.5 -9 L15 -15 L9 -11.5 Z" fill="{t['cat_ear']}"/>
    <!-- Mochi body -->
    <path d="M-21 10 C-22 -8 -14 -14 0 -14 C14 -14 22 -8 21 10 C20 18 13 21 0 21 C-13 21 -20 18 -21 10 Z" fill="{t['cat_body']}" stroke="{t['cat_stroke']}" stroke-width="1.6"/>
    <!-- Cheeks -->
    <ellipse cx="-11" cy="5" rx="3.4" ry="2.1" fill="{t['cat_cheek']}"/>
    <ellipse cx="11" cy="5" rx="3.4" ry="2.1" fill="{t['cat_cheek']}"/>
    <!-- Blinking eyes -->
    <g class="cat-blink">
      <circle cx="-7" cy="1" r="2.1" fill="{t['cat_stroke']}"/>
      <circle cx="7" cy="1" r="2.1" fill="{t['cat_stroke']}"/>
    </g>
    <!-- Mouth -->
    <path d="M-3 4.2 Q0 6.8 3 4.2" fill="none" stroke="{t['cat_stroke']}" stroke-width="1.4" stroke-linecap="round"/>
    <!-- Tiny paws -->
    <ellipse cx="-8" cy="19.5" rx="4.2" ry="2.4" fill="{t['cat_body']}" stroke="{t['cat_stroke']}" stroke-width="1.3"/>
    <ellipse cx="8" cy="19.5" rx="4.2" ry="2.4" fill="{t['cat_body']}" stroke="{t['cat_stroke']}" stroke-width="1.3"/>
  </g>

  <!-- Legend -->
  <text x="686" y="324" fill="{t['legend_text']}" font-size="10.5" text-anchor="end">Less</text>
  {"".join(legend_items)}
  <text x="794" y="324" fill="{t['legend_text']}" font-size="10.5">More</text>
</svg>
'''
    return svg


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user", default="littlexx15")
    parser.add_argument("--input", type=Path, default=None, help="Optional local GraphQL JSON file")
    parser.add_argument("--out-dir", type=Path, default=Path("assets"))
    args = parser.parse_args()

    if args.input and args.input.exists():
        contrib = load_from_json(args.input)
    else:
        token = os.environ.get("GITHUB_TOKEN", "").strip()
        contrib = None
        if token:
            try:
                contrib = fetch_from_graphql(args.user, token)
            except Exception as exc:
                print(f"GraphQL fetch failed ({exc}), falling back to public HTML...")
        if contrib is None:
            contrib = fetch_from_public_html(args.user)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for theme in ("light", "dark"):
        svg = render_svg(contrib, theme, args.user)
        out_path = args.out_dir / f"contrib-3d-{theme}.svg"
        out_path.write_text(svg, encoding="utf-8")
        print(f"Wrote {out_path} ({len(svg)} bytes)")


if __name__ == "__main__":
    main()
