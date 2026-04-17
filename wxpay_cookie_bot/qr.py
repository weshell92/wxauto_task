from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from wxpay_cookie_bot.deps import Dependency, require


@dataclass(frozen=True)
class QrDecodeResult:
    text: str | None


def decode_qr_from_png_bytes(png_bytes: bytes) -> QrDecodeResult:
    cv2 = require(Dependency("cv2", "opencv-python"))
    numpy = require(Dependency("numpy", "numpy"))

    image_array = numpy.frombuffer(png_bytes, dtype=numpy.uint8)
    image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
    if image is None:
        return QrDecodeResult(text=None)

    detector = cv2.QRCodeDetector()
    decoded_text, _, _ = detector.detectAndDecode(image)
    decoded_text = (decoded_text or "").strip()
    return QrDecodeResult(text=decoded_text or None)


def regenerate_qr_png(decoded_text: str, out_path: Path, box_size: int = 12, border: int = 4) -> Path:
    qrcode = require(Dependency("qrcode", "qrcode"))
    constants = require(Dependency("qrcode.constants", "qrcode"))

    qr = qrcode.QRCode(
        version=None,
        error_correction=constants.ERROR_CORRECT_H,
        box_size=box_size,
        border=border,
    )
    qr.add_data(decoded_text)
    qr.make(fit=True)
    image = qr.make_image(fill_color="black", back_color="white")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(str(out_path))
    return out_path

