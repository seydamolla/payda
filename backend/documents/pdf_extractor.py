from math import isfinite
from typing import Iterator

import pymupdf
from PIL import Image

from .file_validator import DocumentError, check_pages, time_left
from .ocr_service import read_image
from .text_cleaner import clean


def extract_pages(data: bytes, deadline: float) -> Iterator[tuple[str, str]]:
    try:
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            if not pdf.is_pdf:
                raise DocumentError("Dosya geçerli bir PDF değil.", 415)
            if pdf.needs_pass:
                raise DocumentError("Şifreli PDF okunamıyor. Şifresiz bir kopya yükleyin.")
            check_pages(pdf.page_count)
            for page in pdf:
                time_left(deadline)
                blocks = page.get_text("blocks", sort=True)
                native = clean("\n\n".join(b[4] for b in blocks if b[6] == 0))
                if any(c.isalnum() for c in native):
                    yield native, "pdf"
                    continue
                # Render only image-based pages; bound the bitmap before allocation.
                size = max(page.rect.width, page.rect.height)
                if not isfinite(size) or size <= 0:
                    raise DocumentError("PDF sayfa boyutu geçersiz.")
                scale = min(3.0, 3000 / size)
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY, alpha=False)
                img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
                if img.getextrema()[0] == img.getextrema()[1]:
                    yield "", "pdf"
                else:
                    yield read_image(img, deadline), "ocr"
    except DocumentError:
        raise
    except (RuntimeError, ValueError, OSError, OverflowError, IndexError, TypeError):
        raise DocumentError("PDF okunamadı. Dosyanın bozuk olmadığını kontrol edin.") from None
