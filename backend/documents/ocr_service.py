from functools import lru_cache
from io import BytesIO
import os
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image, ImageOps

from .file_validator import DocumentError, time_left


def executable() -> str:
    path = os.environ.get("TESSERACT_CMD") or shutil.which("tesseract")
    if path:
        return path
    for env_key in ("ProgramFiles", "LOCALAPPDATA"):
        root = Path(os.environ.get(env_key, ""))
        for subdir in ("Tesseract-OCR", "Programs/Tesseract-OCR"):
            candidate = root / subdir / "tesseract.exe"
            if candidate.is_file():
                return str(candidate)
    portable = Path(sys.prefix) / "Tesseract-OCR" / "tesseract.exe"
    return str(portable) if portable.is_file() else "tesseract"


def _data_dir(command: str) -> str:
    configured = os.environ.get("TESSDATA_PREFIX", "")
    local = os.environ.get("LOCALAPPDATA")
    if configured or not local or (Path(command).parent / "tessdata" / "tur.traineddata").is_file():
        return configured
    user_data = Path(local) / "Tesseract-OCR" / "tessdata"
    return str(user_data) if (user_data / "tur.traineddata").is_file() else ""


def run_ocr(args: list[str], source: bytes, timeout: float) -> str:
    command = executable()
    env = {**os.environ, "OMP_THREAD_LIMIT": "2"}
    if prefix := _data_dir(command):
        env["TESSDATA_PREFIX"] = prefix
    try:
        process = subprocess.run(
            [command, *args], input=source, capture_output=True,
            env=env, timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        raise DocumentError("OCR zaman aşımına uğradı. Daha küçük bir görsel deneyin.", 408) from None
    except OSError:
        raise DocumentError("Tesseract bulunamadı. Türkçe OCR kurulumunu kontrol edin.", 503) from None
    if process.returncode:
        raise DocumentError("OCR başarısız oldu. Görüntüyü ve Türkçe dil paketini kontrol edin.")
    return process.stdout.decode("utf-8", errors="replace")


@lru_cache(maxsize=2)
def languages(command: str, prefix: str) -> str:
    installed = set(run_ocr(["--list-langs"], b"", 8).splitlines())
    if "tur" not in installed:
        raise DocumentError("Türkçe OCR dil paketi bulunamadı. tur.traineddata dosyasını kontrol edin.", 503)
    return "tur+eng" if "eng" in installed else "tur"


def ocr_languages() -> str:
    command = executable()
    return languages(command, _data_dir(command))


def read_image(image: Image.Image, deadline: float) -> str:
    lang = ocr_languages()
    gray = ImageOps.autocontrast(image.convert("L"))
    if max(gray.size) < 1200:
        factor = min(2, 1200 / max(gray.size))
        gray = gray.resize(tuple(max(1, round(x * factor)) for x in gray.size), Image.Resampling.LANCZOS)
    gray.thumbnail((3500, 3500))
    stream = BytesIO()
    gray.save(stream, format="PNG")
    return run_ocr(["stdin", "stdout", "-l", lang, "--dpi", "300", "--psm", "6"],
                   stream.getvalue(), min(35, time_left(deadline)))
