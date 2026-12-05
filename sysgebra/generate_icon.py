"""Generate the SysGebra application icon (.ico and .png) programmatically."""

from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw


def generate_icon(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded square white card with crisp indigo border
    pad = 12
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=44,
        fill=(255, 255, 255, 255),
        outline=(101, 87, 210, 255),
        width=8,
    )

    # Subtle technical grid inside
    grid_step = 44
    for x in range(pad + grid_step, size - pad, grid_step):
        draw.line([(x, pad + 16), (x, size - pad - 16)], fill=(230, 232, 238, 255), width=2)
    for y in range(pad + grid_step, size - pad, grid_step):
        draw.line([(pad + 16, y), (size - pad - 16, y)], fill=(230, 232, 238, 255), width=2)

    # Axes
    draw.line([(40, 196), (216, 196)], fill=(60, 64, 72, 255), width=4)
    draw.line([(52, 42), (52, 210)], fill=(60, 64, 72, 255), width=4)

    # Smooth 2nd-order step-response curve in royal blue / indigo
    pts = []
    for i in range(60):
        u = i / 59.0
        x = 52 + u * 158
        # Underdamped-like smooth rise
        y_norm = 1.0 - math.exp(-3.4 * u) * (math.cos(7.5 * u) + 0.3 * math.sin(7.5 * u))
        y = 196 - y_norm * 116
        pts.append((x, y))
    draw.line(pts, fill=(29, 78, 216, 255), width=10, joint="curve")

    # Pole cross (crimson) in top-right quadrant
    cx, cy = 180, 74
    r = 14
    draw.line([(cx - r, cy - r), (cx + r, cy + r)], fill=(220, 38, 38, 255), width=7)
    draw.line([(cx + r, cy - r), (cx - r, cy + r)], fill=(220, 38, 38, 255), width=7)

    # Zero circle (indigo)
    zx, zy = 104, 112
    draw.ellipse([zx - 10, zy - 10, zx + 10, zy + 10], fill=(255, 255, 255, 255), outline=(101, 87, 210, 255), width=6)

    png_path = out_dir / "sysgebra_icon.png"
    ico_path = out_dir / "sysgebra_icon.ico"
    img.save(png_path, format="PNG")
    img.save(
        ico_path,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    generate_icon(root / "assets")
    print("Generated assets/sysgebra_icon.ico and assets/sysgebra_icon.png")
