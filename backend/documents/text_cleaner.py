import re
import unicodedata

from .file_validator import DocumentError


def decode_txt(data: bytes) -> str:
    encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError:
        raise DocumentError("TXT dosyası okunamadı. Metni UTF-8 olarak kaydedip deneyin.") from None
    if re.search(r"[\x00-\x08\x0b\x0e-\x1f]", text):
        raise DocumentError("Bu dosya düz metin içermiyor.", 415)
    return text


def clean(text: str) -> str:
    # Satır sonu tireleri, sayılar, matematik işaretleri ve Türkçe harfler korunur.
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f\ufeff\u200b\u00ad]", "", text)
    text = "\n".join(re.sub(r"[ \t\u00a0]+", " ", line).strip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


# Bu desenler yalnızca inceleme uyarısı üretir, otomatik veri silmez.
PATTERNS = (
    ("E-posta", re.compile(r"[\w.%+-]{1,64}@[\w.-]{1,190}\.[a-zA-Z]{2,24}\b")),
    ("IBAN", re.compile(r"\bTR(?:[ -]?\d){24}\b", re.I)),
    ("Telefon", re.compile(r"(?<!\d)(?:(?:\+?90|0)[ .-]?)?\(?[2345]\d{2}\)?[ .-]?\d{3}[ .-]?\d{2}[ .-]?\d{2}(?!\d)")),
    ("Kimlik numarası", re.compile(r"\b[1-9]\d{10}\b")),
    ("Ad soyad", re.compile(r"\b(?:adı? soyadı?|öğrenci(?:nin)? adı(?: soyadı)?|isim)\s*[:=][ \t]*[^\n,;]{2,70}", re.I)),
    ("Adres", re.compile(r"\b(?:ev )?adres(?:i)?[ \t]*[:=][ \t]*[^\n]{4,160}", re.I)),
)


def warnings_for(text: str, page: int) -> list[dict]:
    # Frontend String.slice uses UTF-16 code units, not Python code points.
    candidates = sorted((m.start(), -m.end(), label) for label, pattern in PATTERNS for m in pattern.finditer(text))
    warnings = []
    cursor = units = 0
    for start, negative_end, label in candidates:
        if start < cursor:
            continue
        end = -negative_end
        first = units + len(text[cursor:start].encode("utf-16-le")) // 2
        units = first + len(text[start:end].encode("utf-16-le")) // 2
        warnings.append({"page": page, "kind": label, "start": first, "end": units})
        cursor = end
    return warnings
