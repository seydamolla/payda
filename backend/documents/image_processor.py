from io import BytesIO
from math import isfinite

from PIL import Image, ImageOps, UnidentifiedImageError

from .file_validator import DocumentError, IMAGE_FORMATS, MAX_PIXELS


def prepare_image(
    data: bytes, ext: str, rotation: int = 0,
    crop: tuple[float, float, float, float] | None = None,
) -> Image.Image:
    """Rotate clockwise. Crop is left, top, right, bottom normalized after rotation."""
    if rotation not in (0, 90, 180, 270):
        raise DocumentError("Döndürme açısı 0, 90, 180 veya 270 derece olmalı.")
    try:
        with Image.open(BytesIO(data), formats=list(set(IMAGE_FORMATS.values()))) as raw:
            if raw.format != IMAGE_FORMATS[ext]:
                raise DocumentError("Görsel içeriği uzantısıyla eşleşmiyor.", 415)
            if raw.width * raw.height > MAX_PIXELS or max(raw.size) > 20_000:
                raise DocumentError("Görsel çok büyük. 25 megapiksel veya daha küçük bir görsel seçin.", 413)
            if getattr(raw, "n_frames", 1) != 1:
                raise DocumentError("Tek kareli bir görsel seçin.")
            image = ImageOps.exif_transpose(raw)
    except DocumentError:
        raise
    except Image.DecompressionBombError:
        raise DocumentError("Görselin çözünürlüğü çok yüksek.", 413) from None
    except (OSError, UnidentifiedImageError, ValueError, SyntaxError):
        raise DocumentError("Görsel okunamadı. Farklı bir görsel seçin.") from None
    if rotation:
        image = image.rotate(-rotation, expand=True)
    if crop is not None:
        if len(crop) != 4 or any(not isfinite(v) or v < 0 or v > 1 for v in crop):
            raise DocumentError("Geçersiz kırpma alanı.")
        box = [round(v * size) for v, size in zip(crop, image.size * 2)]
        if box[2] <= box[0] or box[3] <= box[1]:
            raise DocumentError("Kırpma alanı boş olamaz.")
        image = image.crop(tuple(box))
    if "A" in image.getbands() or "transparency" in image.info:
        rgba = image.convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    return image.convert("RGB")
