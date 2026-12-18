"""Render VoiceMirror's original microphone mark for Qt, Tk and desktop shells.

Run with the app's Python environment after editing assets/brand/mark.svg.
These are build inputs. End users do not need to run this script.
"""

import os
from pathlib import Path
from struct import pack

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

BRAND = Path(__file__).resolve().parents[1] / "assets/brand"


def png(svg, size):
    renderer = QSvgRenderer(svg.encode())
    if not renderer.isValid():
        raise ValueError("Invalid logo artwork")
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    with QPainter(image) as painter:
        renderer.render(painter)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise OSError("Could not export icon")
    return bytes(buffer.data())


def startup(mark, ink, scale):
    # Use bundled lettering even on a machine with no matching system fonts.
    family = QFontDatabase.addApplicationFont(str(BRAND.parent / "fonts/DM-Sans.ttf"))
    font = QFont(QFontDatabase.applicationFontFamilies(family)[0])
    font.setPixelSize(23)
    font.setWeight(QFont.Weight.DemiBold)
    if hasattr(font, "setVariableAxis"):
        font.setVariableAxis(QFont.Tag("wght"), 600)
    image = QImage(192 * scale, 32 * scale, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    with QPainter(image) as painter:
        painter.scale(scale, scale)
        painter.setFont(font)
        painter.setPen(ink)
        renderer = QSvgRenderer(mark.replace("currentColor", ink).encode())
        renderer.render(painter, QRectF(0, 0, 32, 32))
        painter.drawText(41, 24, "VoiceMirror")
    if not image.save(str(BRAND / f"startup-{scale}x.png")):
        raise OSError("Could not export startup logo")


def export():
    mark = (BRAND / "mark.svg").read_text()
    ink = "#F2F1EC"
    paths = mark.split(">", 1)[1].split("</svg>")[0].strip()
    icon = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
  <rect x=".5" y=".5" width="47" height="47" rx="11" fill="#363D47" stroke="#626B77"/>
  <g transform="translate(8 8)" fill="{ink}">
    {paths}
  </g>
</svg>
'''
    (BRAND / "app-icon.svg").write_text(icon)
    for scale in (1, 2):
        startup(mark, ink, scale)
    images = {n: png(icon, n) for n in (16, 24, 32, 48, 64, 128, 256, 512, 1024)}
    (BRAND / "voicemirror.png").write_bytes(images[256])

    # ICO uses a 16-byte directory entry per image, with 0 denoting 256 px.
    sizes = [n for n in images if n <= 256]
    directory = pack("<HHH", 0, 1, len(sizes))
    data = bytearray()
    for n in sizes:
        pos = 6 + 16 * len(sizes) + len(data)
        directory += pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(images[n]), pos)
        data.extend(images[n])
    (BRAND / "voicemirror.ico").write_bytes(directory + data)

    entries = [
        (16, b"icp4"),
        (32, b"icp5"),
        (64, b"icp6"),
        (128, b"ic07"),
        (256, b"ic08"),
        (512, b"ic09"),
        (1024, b"ic10"),
    ]
    data = b"".join(key + pack(">I", 8 + len(images[n])) + images[n] for n, key in entries)
    (BRAND / "voicemirror.icns").write_bytes(b"icns" + pack(">I", 8 + len(data)) + data)


if __name__ == "__main__":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QGuiApplication([])
    export()
