from pathlib import Path
from typing import Optional

import segno


class QRGenerator:
    def __init__(
        self,
        output_dir: str = "qr_codes",
        size: int = 10,
        error_correction: str = "M",
        color: str = "black",
    ):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.size = size
        self.error_correction = error_correction
        self.color = color

    def generate_qr(self, data: str, filename: Optional[str] = None) -> str:
        """Generate a QR code for the given data and save it to a file."""
        level = self.error_correction.upper()
        qr = segno.make_qr(
            data,
            error=level if level in {"L", "M", "Q", "H"} else "M",
            boost_error=False,
            encoding="utf-8",
        )

        if filename is None:
            filename = f"qr_{hash(data)}.png"

        output_path = self.output_dir / filename
        qr.save(
            str(output_path),
            kind="png",
            scale=self.size,
            border=4,
            dark=self.color,
            light="white",
        )

        return str(output_path)
