# PAYDA

Ders kaynağından öğretmen denetimli etkinliğe. Ortak web uygulaması için tek giriş noktası **backend.main:app**. Yerel demo verileri kullanın. V4 öğretmen uçları hesap doğrulamaz. Sunucuyu internete açmayın.

## Windows · hızlı başlangıç

Python 3.12 ve Node.js ile depo kökünde çalıştırın.

```powershell
.\start.ps1
```

Web adresi http://127.0.0.1:8231/ ve [API belgesi](http://127.0.0.1:8231/docs). İlk kurulum paketleri indirir. AI için Ollama üzerinde qwen3:4b-instruct gerekir. Fotoğraf ve taranmış PDF için Tesseract ve tur.traineddata gerekir. Metin girişi ve metin katmanlı PDF bunlardan bağımsızdır.

## Bileşenler

- [Web, belge okuma ve telefon kamerası](docs/ceyhun.md) — frontend, backend/documents ve backend/phone.py
- [Proje, kuyruk, onay ve çıktı](docs/şeyda.md) — /api/v1, SQLite ve backend/main.py
- [Kalite ve baskı](docs/validation-output.md) — backend/quality ve backend/output
- [AI ve Expo istemcisi](docs/mobil.md) — backend/ai ve mobile. Eski mobil API backend.api.main ayrı bir veritabanıyla korunuyor. Bu servisi ortak web sunucusuyla aynı portta çalıştırmayın. Mobil denemeleri için kendi bilgisayarınızda 127.0.0.1 kullanın.

Modül notlarındaki eski bağımsız çalıştırma komutları yerine ortak web demosu için kökteki start.ps1 dosyasını kullanın. Dalların birleşmesi tüm istemcilerin aynı kayıtları paylaşması anlamına gelmez.

## Kontrol

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m backend.spec
npm.cmd --prefix frontend run check
npm.cmd --prefix mobile ci
npm.cmd --prefix mobile exec -- tsc --noEmit -p mobile/tsconfig.json
```
