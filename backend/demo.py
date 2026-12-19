"""Local development app. Include documents.upload_router.router in the main API later."""
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.requests import Request

from .documents.upload_router import router
from .phone import router as phone_router

app = FastAPI(title="PAYDA • Belge işleme", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d{1,5})?$",
    allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
)
app.include_router(router)
app.include_router(phone_router)

web = Path(__file__).resolve().parents[1] / "frontend" / "out"
if (web / "index.html").is_file():
    app.mount("/", StaticFiles(directory=web, html=True), name="payda")


@app.exception_handler(Exception)
async def fallback_error(request: Request, exc: Exception):
    return JSONResponse({"detail": "Belge işlenemedi. Dosyayı kontrol edip yeniden deneyin."}, status_code=500)
