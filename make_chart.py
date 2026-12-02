"""Draw the one chart in the README:  python make_chart.py

How often a building must be sold, against the cash arranged before death.
Standard library only; writes docs/forced-sale-curve.svg. The output is
deterministic, and the test workflow fails if the committed file is stale.
"""

from __future__ import annotations

from bisect import bisect_right
from decimal import Decimal
from pathlib import Path

from estate_liquidity import (
    ONE,
    SAMPLE_FAMILY,
    ZERO,
    _fall,
    assess,
    draw_shocks,
    due_at_deadline,
    liquidity_to_arrange,
)

OUT = Path(__file__).parent / "docs" / "forced-sale-curve.svg"

# Canvas and plot area, in pixels.
WIDTH, HEIGHT = 760, 430
LEFT, RIGHT, TOP, BOTTOM = 64, 730, 96, 360
X_MIN, X_MAX = 5_000_000, 10_000_000
STEP = 25_000

# Colors: one data color; everything else is ink or hairline.
SURFACE = "#ffffff"
INK = "#191919"
INK_SECONDARY = "#666666"
HAIRLINE = "#e8e8e8"
SERIES = "#257de0"
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"


def x_of(dollars: float) -> float:
    return LEFT + (dollars - X_MIN) / (X_MAX - X_MIN) * (RIGHT - LEFT)


def y_of(share: float) -> float:
    return BOTTOM - share * (BOTTOM - TOP)


def curve() -> tuple[list[tuple[int, float]], Decimal, Decimal]:
    """(cash arranged, chance of a forced sale) pairs, the calm-market gap and
    the amount to arrange."""
    shocks = draw_shocks()
    due = due_at_deadline(SAMPLE_FAMILY)
    liquid = Decimal(SAMPLE_FAMILY.liquid_assets)
    shortfalls = sorted(max(ZERO, due - liquid * (ONE - _fall(fall))) for _, fall in shocks)
    points = []
    for cash in range(X_MIN, X_MAX + 1, STEP):
        still_short = len(shortfalls) - bisect_right(shortfalls, cash)
        points.append((cash, still_short / len(shortfalls)))
    return points, assess(SAMPLE_FAMILY).gap, liquidity_to_arrange(SAMPLE_FAMILY, shocks)


def chance_at(points: list[tuple[int, float]], cash: Decimal) -> float:
    return min(points, key=lambda p: abs(p[0] - cash))[1]


def text(x: float, y: float, body: str, *, size: int = 12, fill: str = INK_SECONDARY,
         anchor: str = "start", weight: str = "400") -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
        f'text-anchor="{anchor}" font-weight="{weight}">{body}</text>'
    )


def marker(x: float, y: float) -> str:
    # A dot with a ring in the surface color, so it stays legible on the line.
    return (
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{SERIES}" '
        f'stroke="{SURFACE}" stroke-width="2"/>'
    )


def build() -> str:
    points, gap, needed = curve()
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
        f'width="{WIDTH}" height="{HEIGHT}" font-family="{FONT}" role="img" '
        f'aria-labelledby="title desc">',
        '<title id="title">Chance a building must be sold, by cash arranged before death</title>',
        '<desc id="desc">With less than the calm-market gap of $6.4 million arranged, a building '
        "is sold in every simulated period. At exactly the gap it is sold in about half of them. "
        f"At ${needed / 1_000_000:.2f} million it is sold in 1 period in 20.</desc>",
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{SURFACE}"/>',
        text(LEFT, 34, "Arranging the calm-market gap is not enough", size=17, fill=INK, weight="600"),
        text(LEFT, 56, "Chance a building must be sold to pay the estate tax, by cash arranged "
             "before death. Sample family; 20,000 simulated periods."),
    ]

    for share in (0.0, 0.25, 0.5, 0.75, 1.0):
        y = y_of(share)
        parts.append(f'<line x1="{LEFT}" y1="{y:.1f}" x2="{RIGHT}" y2="{y:.1f}" stroke="{HAIRLINE}"/>')
        parts.append(text(LEFT - 10, y + 4, f"{share:.0%}", anchor="end"))
    for millions in range(5, 11):
        x = x_of(millions * 1_000_000)
        parts.append(text(x, BOTTOM + 22, f"${millions}M", anchor="middle"))
    parts.append(text((LEFT + RIGHT) / 2, BOTTOM + 48, "Cash arranged before death", anchor="middle"))

    path = " ".join(
        f"{'M' if i == 0 else 'L'}{x_of(cash):.1f},{y_of(share):.1f}"
        for i, (cash, share) in enumerate(points)
    )
    parts.append(
        f'<path d="{path}" fill="none" stroke="{SERIES}" stroke-width="2" '
        f'stroke-linejoin="round" stroke-linecap="round"/>'
    )

    gap_x, gap_y = x_of(float(gap)), y_of(chance_at(points, gap))
    need_x, need_y = x_of(float(needed)), y_of(chance_at(points, needed))
    parts += [
        marker(gap_x, gap_y),
        text(gap_x + 12, gap_y - 16, f"${gap / 1_000_000:.1f}M, the gap in a calm market", fill=INK, weight="600"),
        text(gap_x + 12, gap_y + 1, f"A building is still sold in {chance_at(points, gap):.0%} of periods"),
        marker(need_x, need_y),
        text(need_x + 12, need_y - 24, f"${needed / 1_000_000:.2f}M", fill=INK, weight="600"),
        text(need_x + 12, need_y - 8, "Sold in 1 period in 20"),
        "</svg>",
    ]
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(Path(__file__).parent)}")
