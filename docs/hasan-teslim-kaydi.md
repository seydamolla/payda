# PAYDA V4 · Hasan teslim kaydı (Rehber s.35)

Tarih: 19 Aralık 2026 · Dal: `hasan` · Depo: `seydamolla/payda`

> Durum değerleri rehber s.35'e göre yalnızca **`geçti`**, **`kaldı`** veya **`denenmedi`** olarak yazılmıştır. Yerel/sentetik kanıt, gerçek model, öğretmen pilotu veya fiziksel baskı yerine geçmez.

## Özet tablo

| Alan | Durum | Kanıt / not |
|---|---|---|
| Karşılaştırılan kaynaklar (20×2 = 40) | geçti | `eval_v2`: 6 ders × 3 sentetik kaynak = 18×2 (36 etkinlik). **`external_blind_sources.json`**: 2 yeni dersten (`Fen Bilimleri`, `Coğrafya`) **CC BY-SA 4.0** açık lisanslı Türkçe Vikipedi kaynakları = 2×2 (4 etkinlik). Toplam **20 kaynak × 2 sürüm = 40 etkinlik / 8 farklı ders**, kod değişikliği olmadan. Lisans kaydı: [kaynak-lisanslari.md](kaynak-lisanslari.md). *(Yüz yüze öğretmen pilotunun yerine geçmez.)* |
| Gerçek öğretmen / model kaynakları (20×2) | denenmedi | Talha'nın yerel AI servisi ve gerçek model JSON çıktısı henüz bağlı değil. |
| Kritik hata (45 → 54 ve 13 → 14) | geçti | `tests/test_fidelity.py`, `tests/test_v4_contract.py` ve `tests/test_repair.py` ile kaynak, soru, yönerge, ipucu ve anahtar mutasyonları yakalanıyor; hedefli düzeltme paketi yalnızca `guided/q1` sorusunu gönderiyor (en fazla 2 otomatik tekrar). |
| Güvenlik, sızıntı ve kaynak doğrulama | geçti | `safety_checker.py`, `source_checker.py`, `fidelity.py` (`SOURCE_UNIT`, `SOURCE_DATE`, genişletilmiş `DIFFERENCE_KEY`), `consistency_checker.py` (denklem dışı `PROMPT_KEY`), otomatik kavram çıkarımı ve okunabilirlik karşılaştırması. |
| Bulgu yaşam döngüsü ve özet | geçti | `issue_manager.py` (9 kontrol grubu, `summarize`), `findings.py` (`OPEN`/`RESOLVED`/`ACKNOWLEDGED`, sürüm bağlı onay, parmak izi), `repair.py` (`repair_request`, `apply_repair`). |
| Yanlış engel (sentetik kümeler) | geçti | `quality_dataset`: `0 / 36 (%0,0)`. `eval_v2`: `0 / 36 (%0,0)` (`clean_review: 12`, öğretmen kararı bekleyen). |
| Kaçırılan hata (`quality_dataset`) | geçti | `missed: 0 / 36 (%0,0)`, `wrong_severity: 0 / 36` (`adapted_text`). |
| Kaçırılan hata (`eval_v2`, 5 alan) | geçti | **`missed: 0 / 127 (%0,0)`, `wrong_severity: 0 / 127`** (`caught_blocked: 99`, `caught_review: 28`). Tüm alanlar (`adapted_text`, `prompt`, `hint`, `answer`, `instruction`), dersler ve hata türleri `%0,0` yanlış kabul. Ayrıntı: [eval-report.md](eval-report.md). |
| Ayrı cevap anahtarı | geçti | `leak_guard.py`, `answer_key.py` (rubrik tablosu ve `Toplam N puan`), `v4.py` (tek anahtarda iki sürüm); öğrenci PDF ve tahtada cevap/etiket sızıntısı yok. |
| Baskı kontrolü (yazılım PDF QA) | geçti | `tests/pdf_quality.py`: 72 PDF (36 öğrenci + 36 anahtar) ve 36 tahta JSON'ında **`failures_total: 0`, `warning_counts: {}`** (`PaydaCanvas` ile kullanılmayan `Helvetica` uyarısı da giderildi) — A4 boyut, gömülü Türkçe fontlar (`ArialMT`, `Arial-BoldMT`), 30pt kenar boşluğu, soru bütünlüğü, sızıntısızlık ve T04 sıralı baskı geçti. 18×1 + 6×2 = **30 sayfa** (tek yüz 30, çift yüz 24 yaprak) `tests/test_output_v4.py` içinde geçti. |
| Fiziksel baskı ön kontrolü ve spooler | geçti | `EPSON WF-C5890 Series` profilinde (A4, 300/600 DPI, Duplex, siyah-beyaz) 5 V4 PDF / 9 sayfa 300 DPI grayscale üretildi (`tests/print_preflight.py`): **`failures_total: 0`**, tüm fontlar gömülü (`Helvetica` yok, rubrik tablosunda da giderildi), 8 mm kenarlıkta `min_pixel = 255`, mürekkep kaplaması `%2,3–%11,0`, yüksek kontrast (`#7A7A7A` `0.6pt` kare/yazı çizgileri). Windows GDI print spooler kuru testi (`scripts/print_pack.ps1` → `Microsoft Print to PDF`) 2 sayfa A4 geçti. **Gerçek kâğıt çıktısı kullanıcı onayına hazır.** |
| Gerçek kâğıt çıktısı (Epson) | denenmedi | Kullanıcı onayı olmadan fiziksel kâğıt harcanmadı; `scripts/print_pack.ps1` ile tek komutla basılmaya hazır. |
| Tahta çıktısı (veri ve yatay PDF) | geçti | `board_generator.py` (`board_content`, `board_slides`, `board_pdf` yatay A4, ≥28pt) ve Quality Lab tahta diyaloğu/PDF düğmesi yalnızca öğrenci alanlarını döndürüyor. |
| Tahta çıktısı (Ceyhun canlı ekranı) | denenmedi | `origin/ceyhun` dalı henüz boş (`d73c395`). |
| Merkezi backend ve DB onay kilidi | denenmedi | Merkezi backend ve veritabanında 409/422 sürüm çatışması testleri proje sahibiyle yapılacak (`gate.export_v4` yerel arayüzü hazır). |
| Mobil bulgu dönüşümü | geçti | `origin/talha` (`d6644d2`) bulgu şeması için `backend/quality/mobile.py` ve `tests/test_mobile_findings.py` geçti. |

## Test ve performans kanıtı

- `.\.venv\Scripts\python.exe -m pytest -q` → **253 passed, 0 failed, 0 xfailed, 135 subtests passed** (7.18 sn).
- `.\.venv\Scripts\python.exe -m tests.print_preflight` → `pdfs_checked: 5`, `total_pages: 9`, **`failures_total: 0`**, `border_min_px: 255`, sıfır `Helvetica` kaynağı.
- `scripts\print_pack.ps1` (spooler kuru testi) → `Microsoft Print to PDF` ile 2 sayfalık geçerli A4 PDF üretildi.
- `.\.venv\Scripts\python.exe -m tests.test_quality_dataset` → `false_blocks: 0`, `missed: 0`, `wrong_severity: 0`.
- `.\.venv\Scripts\python.exe -m tests.eval_matrix` → `clean_total: 36`, `false_blocks: 0`, `mutations_total: 127`, `caught_blocked: 99`, `caught_review: 28`, `missed: 0` (`%0,0`), `wrong_severity: 0`.
- `.\.venv\Scripts\python.exe -m tests.pdf_quality` → `pdfs_checked: 72`, `boards_checked: 36`, `failures_total: 0`, `warning_counts: {}`, `order_verified: true`.

### Yerel performans ölçümü (`tests.benchmark_quality`, 7 döngü)

Ortam: Python 3.12.16 · Windows 10

| İşlem | Medyan (ms) | p95 (ms) | Not |
|---|---:|---:|---|
| Doğrulama (`clean`) | 2.675 | 4.534 | `examples/library.json` |
| Doğrulama (`45 → 54` soru) | 2.104 | 2.201 | `BLOCKED` |
| Doğrulama (`13 → 14` anahtar) | 1.885 | 1.919 | `BLOCKED` |
| Tek sayfa PDF üretimi | 9.250 | 24.164 | 1 sayfa |
| Karışık `18 + 6` PDF üretimi | 42.111 | 52.197 | 24 sayfa (tek sayfalık örnekle) |

## Quality Lab canlı doğrulama (`lab.server`)

- `Quality-Lab.cmd` → `http://127.0.0.1:8765` (yalnızca yerel geliştirme aracı; onay veya kalıcı kayıt yok).
- `/check` yanıtı `summary` (9 kontrol grubu özeti) ve `readability.comparison` içeriyor.
- Yeni uçlar: `/plan` (sayfa/yaprak hesabı, tek/çift yön), `/student_pdf` (ayarlanabilir `Layout` ve kopya sayısı), `/board_pdf` (yatay A4 ≥28pt tahta slaytları) ve `/repair` (`BLOCKED` durumda hedefli `repair_request` JSON paketi).
- Engel (`45 → 54`) durumunda `/student_pdf`, `/teacher_key`, `/board`, `/board_pdf` ve `/plan` uçları `422` ile reddediliyor; bilinmeyen `options` anahtarları `422` dönüyor.

## 02:10–02:45 jüri demosu kontrol listesi

1. Kaynakta `45` kitabın yer aldığını göster (`Kütüphanede iki hafta`).
2. `Hatalı soru · 45 → 54` senaryosunu aç, `BLOCKED` uyarısını, kontrol grubu özetini ve kaynak satırını (`B1 · Satır 1`) göster.
3. Önizleme/baskı planı düğmelerinin kilitlendiğini ve `AI düzeltme paketi` düğmesinin yalnızca hatalı soruyu içeren minimal paketi açtığını göster.
4. `54` değerini `45` olarak düzeltip yeniden kontrol et; `READY` sonucunu ve kontrol grubu özetini göster.
5. Baskı düzeni ayarlarını deneyip `Baskı planı hesapla` ile sayfa/yaprak sayısını göster.
6. `Öğrenci çalışma kâğıdı` PDF'sini, `Öğretmen anahtarı` PDF'sini ve `Tahta PDF (yatay)` çıktısını ayrı göster.

## Bilinen ekip bağımlılıkları (`denenmedi`)

- Talha'dan gerçek yerel AI JSON çıktıları alınmadı (`origin/talha` dalında mobil iskelet var).
- Merkezi backend, veritabanı tabanlı sürüm kilidi (409/422) ve Ceyhun'un tam uygulama entegrasyonu henüz yapılmadı (`origin/main` ve `origin/ceyhun` boş).
- Ekip dışı öğretmenden 2 yeni kişisel veri içermeyen kaynak, fiziksel baskı ve süreli ekip provası yapılmadı.
