"""Generate the application icon and the other image files in assets/.

    python tools/make_icon.py

Everything is drawn with Qt, so no image editor or third-party artwork is
needed. Run it again after changing the drawing code below.

Output:
    assets/voxnote.png            256 px application icon
    assets/voxnote.ico            Windows icon with 16 to 256 px images
    assets/arrow-light.png        drop-down arrow, light theme
    assets/arrow-dark.png         drop-down arrow, dark theme
    assets/arrow-up-light.png     the same upwards, for number fields
    assets/arrow-up-dark.png
    assets/check-light.png        check mark, light theme
    assets/check-dark.png         check mark, dark theme
    assets/installer-side.bmp     side picture of the setup wizard
    assets/installer-small.bmp    corner picture of the setup wizard
"""

from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import (  # noqa: E402
    QColor,
    QFont,
    QGuiApplication,
    QImage,
    QPainter,
    QPen,
)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.theme import DARK, LIGHT, font, load_fonts  # noqa: E402

ASSETS = ROOT / "assets"
ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)

# The logo is a V made of the strokes that the voice leaves on the strip: two
# columns of sound that run together into one line. Each tuple is (left edge,
# length) of the left stroke of a row on a 256 unit grid; the right stroke is
# its mirror image. Strokes that reach the middle become one.
ROWS = ((30, 56), (45, 56), (60, 56), (74, 56), (89, 56), (104, 56))
FIRST_ROW, ROW_STEP, STROKE_HEIGHT = 44, 30, 18
# Very small sizes get fewer, thicker strokes on a 16 x 16 grid.
ROWS_SMALL = ((2, 5), (3, 4), (5, 3), (6, 2))
FIRST_ROW_SMALL, ROW_STEP_SMALL, STROKE_HEIGHT_SMALL = 2, 3, 2


def paint_logo(painter: QPainter, size: float) -> None:
    """Draw the logo into a ``size`` x ``size`` square.

    The drawing is defined on a grid and scaled, so every icon size is
    rendered from the description instead of being resized. All edges lie on
    whole pixels; otherwise the strokes would blur into a grey area.
    """
    small = size < 40
    grid = 16 if small else 256
    if small:
        rows, first, step, height = ROWS_SMALL, FIRST_ROW_SMALL, ROW_STEP_SMALL, STROKE_HEIGHT_SMALL
    else:
        rows, first, step, height = ROWS, FIRST_ROW, ROW_STEP, STROKE_HEIGHT

    def pixels(value: float) -> int:
        return int(value * size / grid + 0.5)

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(LIGHT["red"]))
    painter.drawRoundedRect(QRectF(0, 0, size, size), size / 16, size / 16)
    paper = QColor(LIGHT["paper"])
    for index, (left, length) in enumerate(rows):
        y, thickness = pixels(first + index * step), max(1, pixels(height))
        start, end = pixels(left), pixels(left + length)
        if left + length >= grid / 2:
            painter.fillRect(QRectF(start, y, size - 2 * start, thickness), paper)
        else:
            painter.fillRect(QRectF(start, y, end - start, thickness), paper)
            painter.fillRect(QRectF(size - end, y, end - start, thickness), paper)
    painter.restore()


def logo(size: int) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    paint_logo(painter, size)
    painter.end()
    return image


def png_bytes(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    return bytes(data)


def write_ico(path: Path, sizes=ICON_SIZES) -> None:
    """Write a multi-size .ico file with PNG-compressed images."""
    images = [(size, png_bytes(logo(size))) for size in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = len(header) + 16 * len(images)
    directory = b""
    for size, data in images:
        dimension = 0 if size >= 256 else size  # 0 means 256
        directory += struct.pack("<BBBBHHII", dimension, dimension, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    path.write_bytes(header + directory + b"".join(data for _, data in images))


def draw_arrow(color: str, up: bool = False) -> QImage:
    """Small chevron used as the drop-down indicator of combo boxes."""
    image = QImage(24, 24, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 3)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    painter.setPen(pen)
    end, tip = (15, 8) if up else (9, 16)
    painter.drawPolyline([QPointF(5, end), QPointF(12, tip), QPointF(19, end)])
    painter.end()
    return image


def draw_check(color: str) -> QImage:
    """Check mark of ticked boxes."""
    image = QImage(42, 42, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(color), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
    painter.drawPolyline([QPointF(8, 21), QPointF(17, 30), QPointF(34, 12)])
    painter.end()
    return image


def installer_side(width: int = 328, height: int = 628) -> QImage:
    """Tall picture shown on the first and last page of the setup wizard: the
    tape above the "now" line, the name below it."""
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(LIGHT["window"]))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    now, tape = 440, 208
    left = 60
    painter.fillRect(left, 0, tape, now, QColor(LIGHT["paper"]))
    center = left + tape / 2
    # Three phrases with pauses between them; the last one is still red.
    phrases = ((34, 150, "ink"), (186, 304, "ink"), (344, now, "red"))
    y = 8.0
    while y < now:
        phrase = next((p for p in phrases if p[0] <= y < p[1]), None)
        half, color = 3.0, "muted"
        if phrase:
            position = (y - phrase[0]) / (phrase[1] - phrase[0])
            wave = 0.62 + 0.38 * math.sin(y * 0.9) * math.cos(y * 0.37)
            fade = min(1.0, position * 6, (1 - position) * 6 if phrase[2] == "ink" else 1.0)
            half, color = 6 + 82 * wave * fade, phrase[2]
        painter.fillRect(QRectF(center - half, y, 2 * half, 3.2), QColor(LIGHT[color]))
        y += 6.4
    painter.fillRect(0, now, width, 4, QColor(LIGHT["red"]))

    painter.setPen(QColor(LIGHT["ink"]))
    painter.setFont(font(46, QFont.Weight.DemiBold))
    painter.drawText(QRectF(left, now + 32, width - left, 60), 0, "VoxNote")
    painter.setPen(QColor(LIGHT["muted"]))
    painter.setFont(font(20))
    painter.drawText(
        QRectF(left, now + 94, width - left - 10, 70), 0, "Speech to text,\non your own computer"
    )
    painter.end()
    return image


def installer_small(size: int = 110) -> QImage:
    """Square picture shown in the corner of the other wizard pages."""
    image = QImage(size, size, QImage.Format.Format_RGB32)
    image.fill(QColor("#ffffff"))
    painter = QPainter(image)
    margin = 7
    painter.translate(margin, margin)
    paint_logo(painter, size - 2 * margin)
    painter.end()
    return image


def main() -> int:
    app = QGuiApplication(sys.argv)  # noqa: F841 - required for painting
    load_fonts()
    ASSETS.mkdir(exist_ok=True)
    outputs = {
        "voxnote.png": lambda p: logo(256).save(str(p), "PNG"),
        "voxnote.ico": lambda p: (write_ico(p), True)[1],
        "arrow-light.png": lambda p: draw_arrow(LIGHT["ink"]).save(str(p), "PNG"),
        "arrow-dark.png": lambda p: draw_arrow(DARK["ink"]).save(str(p), "PNG"),
        "arrow-up-light.png": lambda p: draw_arrow(LIGHT["ink"], up=True).save(str(p), "PNG"),
        "arrow-up-dark.png": lambda p: draw_arrow(DARK["ink"], up=True).save(str(p), "PNG"),
        "check-light.png": lambda p: draw_check(LIGHT["paper"]).save(str(p), "PNG"),
        "check-dark.png": lambda p: draw_check(DARK["paper"]).save(str(p), "PNG"),
        "installer-side.bmp": lambda p: installer_side().save(str(p), "BMP"),
        "installer-small.bmp": lambda p: installer_small().save(str(p), "BMP"),
    }
    for name, write in outputs.items():
        path = ASSETS / name
        if not write(path):
            print("Could not write", path)
            return 1
        print("Wrote", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
