"""Inline SVG sparklines + a slightly larger area chart for the hero panel."""
from __future__ import annotations

from html import escape


def _safe_range(values: list[float]) -> tuple[float, float]:
    lo = min(values)
    hi = max(values)
    if hi == lo:
        # avoid zero-height; pad ±0.5%
        pad = abs(hi) * 0.005 if hi else 1.0
        return lo - pad, hi + pad
    return lo, hi


def sparkline(
    values: list[float],
    *,
    width: int = 110,
    height: int = 28,
    color: str = "#7cd0ff",
    fill: str | None = "rgba(124,208,255,0.15)",
    baseline: float | None = None,
    baseline_color: str = "rgba(255,255,255,0.18)",
) -> str:
    """Tiny line sparkline SVG.

    If `baseline` is provided, draws a thin horizontal reference line at that
    value (e.g. 1.0 for peg).
    """
    if not values:
        return ""
    n = len(values)
    lo, hi = _safe_range(values + ([baseline] if baseline is not None else []))
    rng = hi - lo or 1.0

    def x(i: int) -> float:
        return 0 if n == 1 else i * (width / (n - 1))

    def y(v: float) -> float:
        return height - ((v - lo) / rng) * height

    pts = " ".join(f"{x(i):.1f},{y(v):.2f}" for i, v in enumerate(values))
    path_d = "M " + " L ".join(pts.split(" "))

    parts = [f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="none">']
    if baseline is not None:
        by = y(baseline)
        parts.append(f'<line x1="0" y1="{by:.2f}" x2="{width}" y2="{by:.2f}" stroke="{baseline_color}" stroke-width="1" stroke-dasharray="2 2"/>')
    if fill:
        fill_d = path_d + f" L {width:.1f},{height} L 0,{height} Z"
        parts.append(f'<path d="{fill_d}" fill="{fill}" stroke="none"/>')
    parts.append(f'<path d="{path_d}" fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>')
    parts.append("</svg>")
    return "".join(parts)


def area_chart(
    values: list[tuple[int, float]],
    *,
    width: int = 1000,
    height: int = 220,
    color: str = "#7cd0ff",
    fill_top: str = "rgba(124,208,255,0.28)",
    fill_bottom: str = "rgba(124,208,255,0.00)",
    label_unit: str = "B",
    pad_left: int = 56,
    pad_right: int = 16,
    pad_top: int = 14,
    pad_bottom: int = 28,
) -> str:
    """Larger area chart with y-axis labels and a few x-axis date ticks."""
    if not values:
        return ""

    inner_w = width - pad_left - pad_right
    inner_h = height - pad_top - pad_bottom
    n = len(values)
    ys = [v for _, v in values]
    lo, hi = _safe_range(ys)
    rng = hi - lo or 1.0
    # Snap y-axis to nicer round numbers for stablecoin mcap (in billions).
    nice_lo = lo
    nice_hi = hi
    rng = nice_hi - nice_lo or 1.0

    def x(i: int) -> float:
        return pad_left if n == 1 else pad_left + i * (inner_w / (n - 1))

    def y(v: float) -> float:
        return pad_top + (1 - (v - nice_lo) / rng) * inner_h

    pts = [(x(i), y(v)) for i, v in enumerate(ys)]
    line_d = "M " + " L ".join(f"{px:.2f},{py:.2f}" for px, py in pts)
    fill_d = line_d + f" L {pts[-1][0]:.2f},{pad_top + inner_h:.2f} L {pts[0][0]:.2f},{pad_top + inner_h:.2f} Z"

    grid_steps = 4
    grid_lines = []
    for i in range(grid_steps + 1):
        gy = pad_top + (i / grid_steps) * inner_h
        gv = nice_hi - (i / grid_steps) * rng
        label = f"${gv/1e9:.0f}{label_unit}"
        grid_lines.append(
            f'<line x1="{pad_left}" y1="{gy:.2f}" x2="{pad_left + inner_w}" y2="{gy:.2f}" stroke="rgba(255,255,255,0.05)" stroke-width="1"/>'
            f'<text x="{pad_left - 8}" y="{gy + 4:.2f}" text-anchor="end" font-size="11" fill="#8a93a0" font-family="Inter, ui-sans-serif">{escape(label)}</text>'
        )

    from datetime import datetime, timezone

    x_ticks = []
    n_xticks = 4
    for i in range(n_xticks + 1):
        idx = round(i * (n - 1) / n_xticks)
        ts, _ = values[idx]
        dt = datetime.fromtimestamp(ts, tz=timezone.utc)
        label = dt.strftime("%b %d")
        tx = x(idx)
        x_ticks.append(
            f'<text x="{tx:.2f}" y="{height - 8}" text-anchor="middle" font-size="11" fill="#8a93a0" font-family="Inter, ui-sans-serif">{escape(label)}</text>'
        )

    gradient_id = "spwAreaGradient"

    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="none">'
        f'<defs><linearGradient id="{gradient_id}" x1="0" x2="0" y1="0" y2="1">'
        f'<stop offset="0%" stop-color="{fill_top}"/><stop offset="100%" stop-color="{fill_bottom}"/></linearGradient></defs>'
        + "".join(grid_lines)
        + f'<path d="{fill_d}" fill="url(#{gradient_id})" stroke="none"/>'
        + f'<path d="{line_d}" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
        + "".join(x_ticks)
        + "</svg>"
    )
