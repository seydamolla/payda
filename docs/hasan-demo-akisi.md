# PAYDA · Canlı Demo Öğrenci Akışı ve Beklenen Sonuçlar (`8-A`)

Tarih: 19 Aralık 2026 · Dal: `feat/diagnostics` · Hazırlayan: Hasan

> **Sunum notu:** Tüm yanılgı etiketleri ve destek yönlendirmeleri kesin bir tanı veya kalıcı öğrenci profili değildir; öğrencinin **o andaki cevabı ve güven seçimine dayalı** geçici çalışma önerisidir.

---

## 1. Ana demo senaryosu — Yanılgı etiketleri ve okuma desteği (`plain` aktifken)

Hazır örnek (`GET /api/v1/learn/example` → **Ardışık yüzde değişimleri**, içerik kaynağı: [percentage_misconceptions.json](../examples/percentage_misconceptions.json)) ile **8-A** sınıfı yayımlanır. Üç ayrı öğrenci oturumu aynı sınıf koduyla katılır:

- **Aynı yanlış şıkkı seçen iki öğrenci** → **aynı etiket** (`100 TL` → **`Y1`**, raporda `wrong_choices` sayacı `2`).
- **Farklı yanlış şıkkı seçen öğrenci** → **farklı etiket** (`80 TL` → **`Y2`**, raporda ayrı satır).
- **Sade ikiz soruyu (`plain`) doğru yapan öğrenci** → **okuma desteği** (`route: "reading"`, `support = lesson.reading`).

| Adım | Öğrenci 1 (`Y1` → **Okuma desteği**) | Öğrenci 2 (`Y1` → **Yöntem desteği**) | Öğrenci 3 (`Y2` → **Temel bilgi desteği**) |
|---|---|---|---|
| **İlk soru** (`100 TL` ± `%20`) | **`100 TL`** (`sure`) → etiket **`Y1`** | **`100 TL`** (`sure`) → etiket **`Y1`** | **`80 TL`** (`sure`) → etiket **`Y2`** |
| **Geçiş** | `plain` (sade ikiz) | `plain` (sade ikiz) | `plain` (sade ikiz) |
| **Sade ikiz (`plain`)** (`60 TL. Önce %50 zam. Sonra %50 indirim.`) | **`45 TL`** (Doğru) | **`60 TL`** (Yanlış, **`Y1`**) | **`30 TL`** (Yanlış, **`Y2`**) |
| **Ara geçiş** | Doğrudan `transfer` | `probe` (`40 TL` ± `%50`) | `probe` (`40 TL` ± `%50`) |
| **Takip sorusu (`probe`)** (`40 TL` ± `%50`) | *(atlandı)* | **`30 TL`** (Doğru) | **`15 TL`** (Yanlış, **`Y3`**) |
| **Yönlendirme (`route`)** | **`reading`** (**Okuma desteği**) | **`strategy`** (**Yöntem desteği**) | **`foundation`** (**Temel bilgi desteği**) |
| **Gösterilen destek** | `lesson.reading` (soruyu 3 kısa adıma bölen okuma rehberi) | `lesson.strategy` (yeni tutar üzerinden işlem yapma) | `lesson.foundation` (yüzde tanımı ve işlem sırası) |
| **Yeni örnek (`transfer`)** (`200 TL` ± `%10`) | **`198 TL`** (Doğru) | **`198 TL`** (Doğru) | **`200 TL`** (Yanlış, **`Y1`**) |
| **Sesli okuma (`listened`)** | İsteğe bağlı `true` | `false` | `false` |

### Üç öğrenci tamamladığında öğretmen raporu (`GET /api/v1/learn/rooms/{code}`)

| Rapor alanı | Beklenen değer |
|---|---|
| `started` / `completed` | `3` / `3` |
| `initial` / `transfer` | `0` / `2` |
| `confident_errors` | `3` |
| `routes` | `{"reading": 1, "strategy": 1, "foundation": 1}` |
| `listened` | Öğrenci 1 sesli okuma kullandıysa `1`, yoksa `0` |
| `wrong_choices` | `Y1` (*zam/indirim birbirini götürüyor*), `Y2` (*zam adımını atlıyor*), `Y3` (*indirim iki kez*) gerçek seçim sayılarıyla listelenir |

*(Not: Öğrenci oturumu kapandığında sınıf veritabanında soru/cevap metni saklanmaz; yalnızca `step`, `scores`, `route`, `confidence`, `tags` ve `listened` tutulur.)*

---

## 2. Eski akış ve sınır durumları (`plain` yoksa / `initial` doğruysa)

| Durum | İlk soru cevabı | Güven | Akış | Yönlendirme (`route`) |
|---|---|---|---|---|
| **Doğrudan uygulama** | **`96 TL`** (Doğru) | `sure` | `probe` ve `plain` atlanır → `transfer` | `direct` (destek yok) |
| **Düşük güvenle doğru** | **`96 TL`** (Doğru) | `unsure` / `guess` | `probe` → `transfer` | `probe` doğru → `strategy`, yanlış → `foundation` |
| **`plain` alanı yoksa (geriye dönük uyum)** | Yanlış | Herhangi | Doğrudan `probe` → `transfer` | `probe` doğru → `strategy`, yanlış → `foundation` |

---

## 3. Jüri karşısında söylenecek tek cümle

> *"Aynı yanlış cevabı veren öğrencilerde aynı olası yanılgı etiketini (`Y1`) grupluyor, farklı yanlış seçenleri (`Y2`) ayırıyoruz. Sadeleştirilmiş soruyu çözebilen öğrenciyi ise matematik eksiği yerine **okuma desteğine** yönlendiriyoruz; bunların tamamı kesin teşhis değil, o anki cevaba dayalı çalışma önerisidir."*

---

## 4. Hızlı doğrulama komutu

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_workshop.py tests/test_readability_and_example.py
```
