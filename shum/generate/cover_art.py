"""A cover drawn by the program for a generated chart that has no picture anywhere (someone talking on
YouTube, a recording of one's own): a gradient picked by the title, a music note and the title itself.
Drawn here, so there is no license to worry about and each song gets its own."""

from __future__ import annotations

import zlib

# five gradients in the program's colors; the title picks one, so the same song always gets the same cover
GRADIENTS = [("#7C3AED", "#EC4899"), ("#2563EB", "#7C3AED"), ("#DB2777", "#F59E0B"),
             ("#0EA5E9", "#22C55E"), ("#9333EA", "#1E1B4B")]


def generic_cover(title: str, size: int = 600) -> bytes:
    """JPEG bytes; b"" when Qt cannot draw here."""
    try:
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
        from PySide6.QtGui import (QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPolygonF,
                                   QTransform)
    except ImportError:
        return b""
    title = (title or "").strip()
    a, b = GRADIENTS[zlib.crc32(title.lower().encode("utf-8")) % len(GRADIENTS)]
    img = QImage(size, size, QImage.Format_RGB32)
    p = QPainter(img)
    try:
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        g = QLinearGradient(0, 0, size, size)
        g.setColorAt(0, QColor(a))
        g.setColorAt(1, QColor(b))
        p.fillRect(img.rect(), g)
        # a big faint double note (one shape, drawn as shapes: no font needed, no brighter overlaps)
        u = size / 100
        note = QPainterPath()
        for x in (34, 62):
            head = QPainterPath()
            head.addEllipse(QRectF(-8 * u, -5.5 * u, 16 * u, 11 * u))
            note.addPath(QTransform().translate((x - 4.5) * u, 47 * u).rotate(-20).map(head))
            note.addRect(QRectF(x * u + 1.5 * u, 12 * u, 4 * u, 35 * u))  # its stem
        note.addPolygon(QPolygonF([QPointF(35.5 * u, 12 * u), QPointF(67.5 * u, 7 * u),
                                   QPointF(67.5 * u, 15 * u), QPointF(35.5 * u, 20 * u)]))  # the beam
        note.setFillRule(Qt.WindingFill)
        p.fillPath(note.simplified(), QColor(255, 255, 255, 80))
        if title:
            p.setPen(QColor("white"))
            f = QFont("Segoe UI")
            f.setPixelSize(int(size * 0.075))
            f.setBold(True)
            p.setFont(f)
            box = QRectF(size * 0.07, size * 0.6, size * 0.86, size * 0.37)  # up to 3 lines
            p.drawText(box, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
                       p.fontMetrics().elidedText(title, Qt.ElideRight, int(box.width() * 2.6)))
    finally:
        p.end()
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "JPG", 90)
    buf.close()
    return bytes(data)
