"""Vẽ icon ứng dụng + mũi tên cho ô số/ô chọn (assets/) bằng Qt, không cần thư viện ảnh ngoài."""
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPen

app = QGuiApplication(sys.argv)
ASSETS = Path(__file__).resolve().parent.parent / "assets"
ASSETS.mkdir(exist_ok=True)


def save(img: QImage, name: str, fmt: str) -> None:
    out = ASSETS / name
    if not img.save(str(out), fmt):
        raise SystemExit(f"Không ghi được {out}")
    print(out)


def canvas(w: int, h: int) -> tuple[QImage, QPainter]:
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    return img, p


# Icon 256px
size = 256
img, p = canvas(size, size)
g = QLinearGradient(0, 0, size, size)
g.setColorAt(0, QColor("#ff5722"))
g.setColorAt(1, QColor("#7b1fa2"))
p.setBrush(g)
p.setPen(Qt.NoPen)
p.drawRoundedRect(QRectF(16, 16, size - 32, size - 32), 48, 48)
p.setBrush(QColor(255, 255, 255, 235))
p.drawRoundedRect(QRectF(92, 44, 72, 128), 12, 12)  # khung dọc 9:16
p.setPen(QColor("white"))
p.setFont(QFont("Segoe UI", 44, QFont.Black))
p.drawText(QRectF(0, 172, size, 70), Qt.AlignCenter, "9:16")
p.end()
save(img, "icon.ico", "ICO")

# Mũi tên chevron 24x14 (QSS thu về 12x7 → nét trên màn hình HiDPI)
for name, pts in (("arrow_up.png", [(3, 11), (12, 3), (21, 11)]), ("arrow_down.png", [(3, 3), (12, 11), (21, 3)])):
    img, p = canvas(24, 14)
    p.setPen(QPen(QColor("#4338ca"), 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline([QPointF(x, y) for x, y in pts])
    p.end()
    save(img, name, "PNG")
