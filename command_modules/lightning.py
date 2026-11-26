# lightning.py
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import LineCollection
import matplotlib.cm as cm
import matplotlib.colors as mcolors

def render_lightning_overlay(
    pts,
    canvas_size,
    center=None,
    out_path="lightning.png",
    line_width=2
):
    if not pts:
        return None

    if center is None:
        cx, cy = canvas_size / 2, canvas_size / 2
    else:
        cx, cy = center

    fig, ax = plt.subplots(figsize=(12.8, 12.8), dpi=100)
    fig.patch.set_alpha(0)
    ax.set_facecolor((0, 0, 0, 0))

    # build segments (center -> point)
    segments = []
    values = []

    for x, y in pts:
        segments.append([(cx, cy), (x, y)])
        values.append(np.hypot(x - cx, y - cy))

    values = np.array(values)
    if len(values) == 0:
        return None

    norm = mcolors.Normalize(vmin=values.min(), vmax=values.max() if values.max() != values.min() else values.min() + 1)
    cmap = mcolors.LinearSegmentedColormap.from_list(
        "white_black",
        ["red", "red", "blue"]
    )

    lc = LineCollection(
        segments,
        cmap=cmap,
        norm=norm,
        linewidths=line_width,
        alpha=0.9
    )

    lc.set_array(values)
    ax.add_collection(lc)

    # reverse glow (faint return lines)
    for x, y in pts:
        ax.plot([x, cx], [y, cy], linewidth=line_width * 0.5, color="white", alpha=0.15)

    ax.scatter([cx], [cy], s=80, color="yellow", edgecolors="black", linewidths=0.5)

    ax.set_xlim(0, canvas_size)
    ax.set_ylim(0, canvas_size)
    ax.axis("off")

    plt.savefig(out_path, transparent=True, bbox_inches="tight", pad_inches=0)
    plt.close(fig)

    return out_path