"""Printable layout settings for PAYDA worksheets."""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Layout:
    font_size: float = 11.5
    line_spacing: float = 1.5
    answer_lines: int = 3
    header: bool = True

    def __post_init__(self):
        if (
            isinstance(self.font_size, bool)
            or not isinstance(self.font_size, (int, float))
            or not math.isfinite(self.font_size)
            or not (10 <= self.font_size <= 18)
        ):
            raise ValueError("Yazı boyutu 10 ile 18 arasında bir sayı olmalı.")
        if (
            isinstance(self.line_spacing, bool)
            or not isinstance(self.line_spacing, (int, float))
            or not math.isfinite(self.line_spacing)
            or not (1.2 <= self.line_spacing <= 2.0)
        ):
            raise ValueError("Satır aralığı 1.2 ile 2.0 arasında bir sayı olmalı.")
        if type(self.answer_lines) is not int or not (1 <= self.answer_lines <= 12):
            raise ValueError("Yanıt satırı sayısı 1 ile 12 arasında bir tam sayı olmalı.")
        if type(self.header) is not bool:
            raise ValueError("Üst bilgi ayarı mantıksal (bool) değer olmalı.")

    @classmethod
    def from_supports(cls, supports=()) -> "Layout":
        if supports and "wide_spacing" in supports:
            return cls(font_size=13, line_spacing=1.8, answer_lines=5)
        return cls()


def coerce_layout(wide_or_layout) -> Layout:
    """Accept either a Layout instance or a legacy wide-spacing boolean."""
    if isinstance(wide_or_layout, Layout):
        return wide_or_layout
    if type(wide_or_layout) is bool:
        return Layout(font_size=13, line_spacing=1.8, answer_lines=5) if wide_or_layout else Layout()
    raise ValueError("Düzen ayarı Layout veya bool olmalı.")
