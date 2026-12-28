#!/usr/bin/env python3
"""Generate icon.png for the Kali Swiss Army Knife: a red rounded
square with a white cross, drawn with Qt so no image assets are
needed. Run once; the app does not depend on this script."""

import os
import sys

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen
from PySide6.QtWidgets import QApplication

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "icon.png")
SIZE = 256


def main():
    app = QApplication(sys.argv)
    img = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#d52b1e"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(8, 8, SIZE - 16, SIZE - 16), 42, 42)
    p.setBrush(QColor("#ffffff"))
    bar_w = 44
    cx = SIZE / 2
    p.drawRect(QRectF(cx - bar_w / 2, 52, bar_w, SIZE - 104))
    p.drawRect(QRectF(52, cx - bar_w / 2, SIZE - 104, bar_w))
    p.setPen(QPen(QColor("#ffffff"), 10))
    p.drawLine(int(cx + 62), int(cx + 62), int(SIZE - 40), int(SIZE - 40))
    p.end()
    img.save(OUT)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
