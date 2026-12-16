"""Geometry for the small server-rendered SVG charts (no chart library)."""
from dataclasses import dataclass
from decimal import Decimal
from math import ceil, floor, log10

WIDTH, HEIGHT = 1000, 220
LEFT, RIGHT, TOP, BOTTOM = 0, 0, 12, 0
RADIUS = 4


@dataclass
class Bar:
    path: str      # the bar, rounded at the top, flat on the baseline; "" for an empty day
    hit_x: float   # the hover target spans the whole column, taller than the bar
    hit_width: float
    label: str     # tooltip title
    detail: str    # tooltip body
    value: Decimal


def nice_step(top: float, steps: int = 4) -> float:
    """A round step (1, 2, 2.5 or 5 × 10^n) so ``steps`` of them reach ``top``."""
    raw = top / steps
    magnitude = 10 ** floor(log10(raw))
    for factor in (1, 2, 2.5, 5, 10):
        if raw <= factor * magnitude:
            return factor * magnitude
    return 10 * magnitude


def short_taka(value: float) -> str:
    if value >= 100_000:
        return f"৳{value / 100_000:g}L"
    if value >= 1000:
        return f"৳{value / 1000:g}k"
    return f"৳{value:g}"


def bar_path(x: float, y: float, width: float, baseline: float) -> str:
    """A bar with 4px rounded top corners and a square foot on the baseline."""
    r = min(RADIUS, width / 2, baseline - y)
    return (f"M{x:.1f},{baseline:.1f}V{y + r:.1f}Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f}"
            f"H{x + width - r:.1f}Q{x + width:.1f},{y:.1f} {x + width:.1f},{y + r:.1f}V{baseline:.1f}Z")


def daily_bars(days: list[dict]) -> dict:
    """Chart data for ``[{day, value, count}]``: bars, gridlines and day labels in a 1000×220 viewBox."""
    baseline = HEIGHT - BOTTOM
    plot_height = baseline - TOP
    column = (WIDTH - LEFT - RIGHT) / len(days)
    bar_width = max(column * 0.62, 2)
    peak = max((float(day["value"]) for day in days), default=0)
    step = nice_step(peak) if peak else 1000
    top = step * max(ceil(peak / step), 1)

    def y_for(value: float) -> float:
        return baseline - value / top * plot_height

    bars, labels = [], []
    for index, day in enumerate(days):
        x = LEFT + index * column
        value = float(day["value"])
        path = bar_path(x + (column - bar_width) / 2, y_for(value), bar_width, baseline) if value else ""
        orders = f"{day['count']} order{'s' if day['count'] != 1 else ''}"
        bars.append(Bar(path=path, hit_x=round(x, 1), hit_width=round(column, 1), value=day["value"],
                        label=day["day"].strftime("%a %-d %b"), detail=orders))
        if (len(days) - 1 - index) % 7 == 0:  # every 7th day, counted back from today
            labels.append({"x": round(x + column / 2, 1), "text": day["day"].strftime("%-d %b")})
    grid = [{"y": round(y_for(step * i), 1), "text": short_taka(step * i)} for i in range(int(top / step) + 1)]
    return {"bars": bars, "grid": grid, "labels": labels, "width": WIDTH, "height": HEIGHT, "left": LEFT,
            "right": WIDTH - RIGHT, "baseline": baseline, "hit_top": TOP,
            "hit_height": plot_height}
