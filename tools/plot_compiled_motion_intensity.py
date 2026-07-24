"""Plot all compiled Labubu motions as normalized pose-intensity curves."""

from __future__ import annotations

import argparse
import html
import json
import math
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from compiler.canonical_evaluator import evaluate_trajectory
from compiler.trajectory_binary import verify_trajectory_binary


COLORS = (
    "#2563eb",
    "#dc2626",
    "#059669",
    "#7c3aed",
    "#ea580c",
    "#0891b2",
    "#c026d3",
    "#65a30d",
    "#4f46e5",
    "#be123c",
)


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _intensity(state: dict, joint_specs: dict) -> float:
    """RMS displacement from default, normalized by each joint's reach."""
    normalized = []
    for name, joint_state in state.items():
        spec = joint_specs[name]
        default = float(spec["default"])
        limits = spec["limits"]
        reach = max(
            abs(float(limits["lower"]) - default),
            abs(float(limits["upper"]) - default),
        )
        normalized.append((float(joint_state["position"]) - default) / reach)
    return math.sqrt(sum(value * value for value in normalized) / len(normalized))


def _escape(value: object) -> str:
    return html.escape(str(value), quote=True)


def build_svg(models: list[dict], joint_specs: dict, *, samples: int) -> str:
    width, height = 1500, 900
    left, right, top, bottom = 120, 60, 100, 190
    plot_width = width - left - right
    plot_height = height - top - bottom

    curves: list[tuple[str, list[tuple[float, float]]]] = []
    for model in models:
        duration_us = int(model["duration_us"])
        points = []
        for index in range(samples + 1):
            time_us = round(duration_us * index / samples)
            state = evaluate_trajectory(model, time_us)
            points.append((time_us / 1_000_000.0, _intensity(state, joint_specs)))
        curves.append((model["motion_id"], points))

    max_time = max(points[-1][0] for _, points in curves)
    raw_max_intensity = max(value for _, points in curves for _, value in points)
    y_max = max(0.1, math.ceil(raw_max_intensity * 10.0) / 10.0)

    def x_position(value: float) -> float:
        return left + value / max_time * plot_width

    def y_position(value: float) -> float:
        return top + plot_height - value / y_max * plot_height

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        "<style>",
        "text { font-family: Inter, Arial, sans-serif; fill: #172033; }",
        ".grid { stroke: #dbe3ef; stroke-width: 1; }",
        ".axis { stroke: #526078; stroke-width: 1.5; }",
        ".tick { font-size: 16px; fill: #526078; }",
        ".label { font-size: 19px; font-weight: 600; }",
        ".legend { font-size: 16px; }",
        "</style>",
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<text x="750" y="42" text-anchor="middle" font-size="28" font-weight="700">'
        "Labubu 10 cm — Compiled Motion Intensity"
        "</text>",
        '<text x="750" y="72" text-anchor="middle" font-size="16" fill="#526078">'
        "RMS joint displacement from default, normalized by each joint range"
        "</text>",
    ]

    x_step = 2.0
    x_tick = 0.0
    while x_tick <= max_time + 1e-9:
        x = x_position(x_tick)
        parts.append(f'<line class="grid" x1="{x:.2f}" y1="{top}" x2="{x:.2f}" y2="{top + plot_height}"/>')
        parts.append(
            f'<text class="tick" x="{x:.2f}" y="{top + plot_height + 27}" '
            f'text-anchor="middle">{x_tick:g}</text>'
        )
        x_tick += x_step

    y_steps = 5
    for index in range(y_steps + 1):
        value = y_max * index / y_steps
        y = y_position(value)
        parts.append(f'<line class="grid" x1="{left}" y1="{y:.2f}" x2="{left + plot_width}" y2="{y:.2f}"/>')
        parts.append(
            f'<text class="tick" x="{left - 18}" y="{y + 6:.2f}" '
            f'text-anchor="end">{value:.2f}</text>'
        )

    parts.extend(
        [
            f'<line class="axis" x1="{left}" y1="{top + plot_height}" '
            f'x2="{left + plot_width}" y2="{top + plot_height}"/>',
            f'<line class="axis" x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_height}"/>',
            f'<text class="label" x="{left + plot_width / 2:.2f}" y="{height - 118}" '
            'text-anchor="middle">Compiled time (seconds)</text>',
            f'<text class="label" x="30" y="{top + plot_height / 2:.2f}" '
            'text-anchor="middle" transform="rotate(-90 30 '
            f'{top + plot_height / 2:.2f})">Normalized pose intensity</text>',
        ]
    )

    for index, (motion_id, points) in enumerate(curves):
        color = COLORS[index % len(COLORS)]
        polyline = " ".join(
            f"{x_position(time):.2f},{y_position(value):.2f}" for time, value in points
        )
        parts.append(
            f'<polyline points="{polyline}" fill="none" stroke="{color}" '
            'stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>'
        )

    legend_top = height - 82
    column_width = 290
    legend_left = 45
    for index, (motion_id, _) in enumerate(curves):
        column = index % 5
        row = index // 5
        x = legend_left + column * column_width
        y = legend_top + row * 30
        color = COLORS[index % len(COLORS)]
        parts.append(
            f'<line x1="{x}" y1="{y - 5}" x2="{x + 30}" y2="{y - 5}" '
            f'stroke="{color}" stroke-width="4"/>'
        )
        parts.append(
            f'<text class="legend" x="{x + 39}" y="{y}">{_escape(motion_id)}</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def build_png(
    models: list[dict],
    joint_specs: dict,
    output: Path,
    *,
    svg_output: Path | None = None,
) -> None:
    """Render every official integer trajectory sample without connecting it."""
    import os

    matplotlib_config = Path("/tmp/labubu_matplotlib")
    matplotlib_config.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(matplotlib_config))
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.style.use("seaborn-v0_8-whitegrid")
    figure, axis = plt.subplots(figsize=(16, 9))
    for index, model in enumerate(models):
        binary_path = output.parent / f"{model['motion_id']}.trajectory.bin"
        trajectory = verify_trajectory_binary(
            binary_path,
            robot_profile_hash=model["robot_profile_hash"],
            joint_order=model["joint_order"],
        )
        header = trajectory["header"]
        scale = float(header["position_scale"])
        times = []
        intensities = []
        for sample in trajectory["samples"]:
            state = {
                name: {"position": sample["positions"][joint_index] / scale}
                for joint_index, name in enumerate(header["joint_order"])
            }
            times.append(sample["time_us"] / 1_000_000.0)
            intensities.append(_intensity(state, joint_specs))
        axis.scatter(
            times,
            intensities,
            color=COLORS[index % len(COLORS)],
            marker=".",
            s=2.0,
            alpha=0.55,
            linewidths=0,
            label=model["motion_id"],
            rasterized=True,
        )

    axis.set_title(
        "Labubu 10 cm — Compiled Motion Intensity",
        fontsize=20,
        fontweight="bold",
        pad=18,
    )
    axis.text(
        0.5,
        1.01,
        "RMS joint displacement from default, normalized by each joint range",
        transform=axis.transAxes,
        ha="center",
        va="bottom",
        fontsize=11,
        color="#526078",
    )
    axis.set_xlabel("Compiled time (seconds)", fontsize=13, fontweight="semibold")
    axis.set_ylabel("Normalized pose intensity", fontsize=13, fontweight="semibold")
    axis.set_xlim(left=0)
    axis.set_ylim(bottom=0)
    axis.grid(True, color="#dbe3ef", linewidth=0.8)
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    axis.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.13),
        ncol=5,
        frameon=False,
        fontsize=10,
    )
    figure.tight_layout(rect=(0, 0.07, 1, 1))
    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, dpi=220, bbox_inches="tight", facecolor="white")
    if svg_output is not None:
        figure.savefig(svg_output, bbox_inches="tight", facecolor="white")
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--models",
        type=Path,
        default=PROJECT_ROOT / "compiled/labubu_10cm",
        help="Directory containing *.trajectory_model.json files",
    )
    parser.add_argument(
        "--description",
        type=Path,
        default=PROJECT_ROOT / "robot/labubu_10cm_description.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "compiled/labubu_10cm/motion_intensity.svg",
    )
    parser.add_argument(
        "--png-output",
        type=Path,
        default=PROJECT_ROOT / "compiled/labubu_10cm/motion_intensity.png",
    )
    parser.add_argument("--samples", type=int, default=800)
    args = parser.parse_args()
    if args.samples < 2:
        parser.error("--samples must be at least 2")

    model_paths = sorted(args.models.glob("*.trajectory_model.json"))
    if len(model_paths) != 10:
        parser.error(f"expected 10 trajectory models, found {len(model_paths)}")
    models = [_load_json(path) for path in model_paths]
    description = _load_json(args.description)
    build_png(
        models,
        {
            name: description["joints"][name]
            for name in description["active_joint_list"]
        },
        args.png_output,
        svg_output=args.output,
    )
    print(args.output)
    print(args.png_output)


if __name__ == "__main__":
    main()
