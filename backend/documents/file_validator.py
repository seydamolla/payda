from pathlib import Path
from time import monotonic

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 5
MAX_PIXELS = 25_000_000
MAX_TEXT = 500_000
FORM_LIMIT = MAX_BYTES + 64 * 1024
IMAGE_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}


class DocumentError(ValueError):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def validate_file(name: str, data: bytes) -> str:
    if not data:
        raise DocumentError("Dosya boş. İçeriği olan bir belge seçin.")
    if len(data) > MAX_BYTES:
        raise DocumentError("Dosya boyutu 10 MB sınırını aşıyor.", 413)
    ext = Path(name).suffix.lower()
    if ext not in {*IMAGE_FORMATS, ".txt", ".pdf"}:
        raise DocumentError("PDF, JPG, PNG, WebP veya TXT dosyası seçin.", 415)
    if (ext == ".pdf") != data.startswith(b"%PDF-"):
        raise DocumentError("Dosya içeriği uzantısıyla eşleşmiyor.", 415)
    return ext


def check_pages(count: int) -> None:
    if count < 1:
        raise DocumentError("Belgenin içinde sayfa bulunamadı.")
    if count > MAX_PAGES:
        raise DocumentError(f"Belge en çok {MAX_PAGES} sayfa olabilir.", 413)


def check_text(length: int) -> None:
    if length > MAX_TEXT:
        raise DocumentError("Çıkarılan metin çok uzun. Belgeyi daha küçük parçalara bölün.", 413)


def time_left(deadline: float) -> float:
    seconds = deadline - monotonic()
    if seconds <= 0:
        raise DocumentError("İşlem zaman aşımına uğradı. Daha az sayfayla deneyin.", 408)
    return seconds
