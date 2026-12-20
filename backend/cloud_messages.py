"""Safe user guidance for cloud errors at the HTTP and job boundaries."""

from fastapi import HTTPException

from .ai.cloud_client import CloudConnectionError, CloudError
from .ai.model_manager import ModelUnavailable


def _quota_delay(exc: CloudError) -> int | None:
    delay = getattr(exc, "retry_after", None)
    if getattr(exc, "status_code", None) == 429 and type(delay) is int and delay >= 0:
        return delay
    return None


def cloud_error_message(exc: CloudError) -> str:
    status = getattr(exc, "status_code", None)
    if isinstance(exc, ModelUnavailable) or status == 401:
        return "Bulut hizmetinin API anahtarı eksik veya geçersiz. Sunucu ayarlarını kontrol edin."
    if status == 403:
        return "Bulut modeline erişim reddedildi. API anahtarının model izinlerini kontrol edin."
    if status == 404:
        return "Bulut modeli bulunamadı. Sunucudaki model ayarlarını kontrol edin."
    if status == 413:
        return "İstek bulut modelinin boyut sınırını aşıyor. Daha kısa bir kaynak veya daha az soru deneyin."
    if status == 429:
        delay = _quota_delay(exc)
        if delay:
            return f"Bulut hizmetinin kullanım sınırına ulaşıldı. {delay} saniye sonra tekrar deneyin."
        return "Bulut hizmetinin kullanım sınırına ulaşıldı. Kotanızı kontrol edip tekrar deneyin."
    if status in (408, 504) or getattr(exc, "timed_out", False):
        return "Bulut modelinin yanıt süresi doldu. Daha kısa bir kaynakla tekrar deneyin."
    if isinstance(exc, CloudConnectionError):
        return "Bulut hizmetine bağlanılamadı. Sunucunun internet bağlantısını kontrol edin."
    if status is not None and 400 <= status < 500:
        return "Bulut hizmeti isteği reddetti. Kaynağı, soru sayısını ve model ayarlarını kontrol edin."
    return "Bulut hizmeti geçici olarak kullanılamıyor. Daha sonra yeniden deneyin."


def cloud_http_error(exc: CloudError) -> HTTPException:
    delay = _quota_delay(exc)
    headers = {"Retry-After": str(delay)} if delay is not None else None
    return HTTPException(503, cloud_error_message(exc), headers=headers)
