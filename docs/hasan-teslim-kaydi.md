# PAYDA V4 · Hasan teslim kaydı (Rehber s.35)

Tarih: 19 Aralık 2026 · Dal: `hasan` · Depo: `seydamolla/payda`

> Durum değerleri rehber s.35'e göre yalnızca **`geçti`**, **`kaldı`** veya **`denenmedi`** olarak yazılmıştır. Yerel/sentetik kanıt, gerçek model, öğretmen pilotu veya fiziksel baskı yerine geçmez.

## Özet tablo

| Alan | Durum | Kanıt / not |
|---|---|---|
| Karşılaştırılan kaynaklar (sentetik) | geçti | `quality_dataset`: 18 kaynak × 2 = 36 temiz + 36 bozulma. `eval_v2`: 6 ders × 3 kaynak = 18 kaynak × 2 sürüm (36 temiz, 75 mutasyon tanımı / 127 değerlendirme, tüm 5 alan ve 6 tür). Ekip dışı öğretmenden alınan 2 yeni gerçek kaynak **eksik**. |
| Gerçek öğretmen / model kaynakları (20×2) | denenmedi | Talha'nın yerel AI servisi ve gerçek model JSON çıktısı henüz bağlı değil. |
| Kritik hata (45 → 54 ve 13 → 14) | geçti | `tests/test_fidelity.py`, `tests/test_v4_contract.py` ve `tests/test_repair.py` ile kaynak, soru, yönerge ve anahtar mutasyonları yakalanıyor; hedefli düzeltme paketi yalnızca `guided/q1` sorusunu gönderiyor (en fazla 2 otomatik tekrar). |
| Güvenlik, sızıntı ve kaynak doğrulama | geçti | `safety_checker.py` (`LABEL_LEAK`, `PERSONAL_DATA`, `MARKUP`, `INSTRUCTION_INJECTION`, `CURRICULUM_CODE`), `source_checker.py` (`QUOTE_MISMATCH`, `PROCEDURE_STEP_*`, `FIGURE_DEPENDENCY`, `SOURCE_OMISSION`), otomatik kavram çıkarımı ve okunabilirlik karşılaştırması. |
| Bulgu yaşam döngüsü ve özet | geçti | `issue_manager.py` (9 kontrol grubu, `summarize`), `findings.py` (`OPEN`/`RESOLVED`/`ACKNOWLEDGED`, sürüm bağlı onay, parmak izi), `repair.py` (`repair_request`, `apply_repair`). |
| Yanlış engel (sentetik kümeler) | geçti | `quality_dataset`: `0 / 36 (%0,0)`. `eval_v2`: `0 / 36 (%0,0)` (`clean_review: 12`, öğretmen kararı bekleyen). |
| Kaçırılan hata (`quality_dataset`) | geçti | `missed: 0 / 36 (%0,0)`, `wrong_severity: 0 / 36` (`adapted_text`). |
| Kaçırılan hata (`eval_v2`, 5 alan) | kaldı | `missed: 8 / 127 (%6,3)`, `wrong_severity: 10 / 127` (`adapted_text`: 0/86, `hint`: 0/12, `answer`: 2/14, `prompt`: 4/9, `instruction`: 2/6). Ayrıntı: `docs/eval-report.md`. |
| Ayrı cevap anahtarı | geçti | `leak_guard.py`, `answer_key.py` (rubrik tablosu ve `Toplam N puan`), `v4.py` (tek anahtarda iki sürüm); öğrenci PDF ve tahtada cevap/etiket sızıntısı yok. |
| Baskı kontrolü (yazılım PDF QA) | geçti | `tests/pdf_quality.py`: 72 PDF (36 öğrenci + 36 anahtar) ve 36 tahta JSON'ında **`failures_total: 0`** — A4 boyut, gömülü Türkçe fontlar (`ArialMT`, `Arial-BoldMT`), 30pt kenar boşluğu, soru bütünlüğü, sızıntısızlık ve T04 sıralı baskı geçti. 18×1 + 6×2 = **30 sayfa** (tek yüz 30, çift yüz 24 yaprak) `tests/test_output_v4.py` içinde geçti. |
| Fiziksel baskı kontrolü | denenmedi | Yazıcıdan fiziksel çıktı alınmadı. |
| Tahta çıktısı (veri ve yatay PDF) | geçti | `board_generator.py` (`board_content`, `board_slides`, `board_pdf` yatay A4, ≥28pt) ve Quality Lab tahta diyaloğu yalnızca öğrenci alanlarını döndürüyor. |
| Tahta çıktısı (Ceyhun canlı ekranı) | denenmedi | `origin/ceyhun` dalı henüz boş (`d73c395`). |
| Merkezi backend ve DB onay kilidi | denenmedi | Merkezi backend ve veritabanında 409/422 sürüm çatışması testleri proje sahibiyle yapılacak (`gate.export_v4` yerel arayüzü hazır). |
| Mobil bulgu dönüşümü | geçti | `origin/talha` (`d6644d2`) bulgu şeması için `backend/quality/mobile.py` ve `tests/test_mobile_findings.py` geçti. |

## Test ve performans kanıtı

- `.\.venv\Scripts\python.exe -m pytest -q` → **251 passed, 10 xfailed, 135 subtests passed** (12.03 sn; `xfail` maddeleri `eval_v2` içindeki bilinen açıkları izliyor).
- `.\.venv\Scripts\python.exe -m tests.test_quality_dataset` → `false_blocks: 0`, `missed: 0`, `wrong_severity: 0`.
- `.\.venv\Scripts\python.exe -m tests.eval_matrix` → `clean_total: 36`, `false_blocks: 0`, `mutations_total: 127`, `caught_blocked: 89`, `caught_review: 30`, `missed: 8` (`%6,3`), `wrong_severity: 10`.
- `.\.venv\Scripts\python.exe -m tests.pdf_quality` → `pdfs_checked: 72`, `boards_checked: 36`, `failures_total: 0`, `order_verified: true`.

### Yerel performans ölçümü (`tests.benchmark_quality`, 7 döngü)

Ortam: Python 3.12.16 · Windows 10

| İşlem | Medyan (ms) | p95 (ms) | Not |
|---|---:|---:|---|
| Doğrulama (`clean`) | 3.198 | 4.885 | `examples/library.json` |
| Doğrulama (`45 → 54` soru) | 4.296 | 4.765 | `BLOCKED` |
| Doğrulama (`13 → 14` anahtar) | 4.553 | 5.807 | `BLOCKED` |
| Tek sayfa PDF üretimi | 18.804 | 48.617 | 1 sayfa |
| Karışık `18 + 6` PDF üretimi | 94.266 | 128.010 | 24 sayfa (tek sayfalık örnekle) |

## Quality Lab canlı doğrulama (`lab.server`)

- `Quality-Lab.cmd` → `http://127.0.0.1:8765` (yalnızca yerel geliştirme aracı; onay veya kalıcı kayıt yok).
- `/check` yanıtı artık `summary` (9 kontrol grubu özeti: `"9 kontrol grubu geçti."`) ve `readability.comparison` (uzun cümle, en uzun cümle, uzun sözcük oranı, açıklayıcı notlar) içeriyor; V4 `validate_variants` de `summary` alanını döndürüyor.
- `/student_pdf` ve `/teacher_key` gerçek `%PDF` döndürüyor, her ikisinde `ONAYSIZ` etiketi var; `13 kitap` yalnızca öğretmen anahtarında yer alıyor.
- Engel (`45 → 54`) durumunda `/student_pdf`, `/teacher_key` ve `/board` uçları `422` ile reddediliyor.

## 02:10–02:45 jüri demosu kontrol listesi

1. Kaynakta `45` kitabın yer aldığını göster (`Kütüphanede iki hafta`).
2. `Hatalı soru · 45 → 54` senaryosunu aç, `BLOCKED` uyarısını, kontrol grubu özetini ve kaynak satırını (`B1 · Satır 1`) göster.
3. Önizleme ve PDF indirme düğmelerinin kilitlendiğini göster.
4. `54` değerini `45` olarak düzeltip yeniden kontrol et; `READY` sonucunu ve kontrol grubu özetini göster.
5. `Öğrenci çalışma kâğıdı` PDF'sini aç (cevap yok, `ONAYSIZ` etiketli).
6. `Öğretmen anahtarı` PDF'sini ve `Tahta görünümü`nü ayrı göster.

## Bilinen eksikler ve ekip bağımlılıkları

- `eval_v2` içindeki kalan 8 kaçırma / 10 önem seviyesi farkı (`prompt`, `instruction`, `gs_mosaic` — bkz. [eval-report.md](eval-report.md)).
- `pdf_quality.py` uyarısı: ReportLab varsayılan kaynak listesinde kullanılmayan, gömülü olmayan `Helvetica` kaydı (kullanılan tüm fontlar `ArialMT` ve `Arial-BoldMT` gömülü).
- Talha'dan gerçek yerel AI JSON çıktıları alınmadı (`origin/talha` dalında mobil iskelet var).
- Merkezi backend, veritabanı tabanlı sürüm kilidi (409/422) ve Ceyhun'un tam uygulama entegrasyonu henüz yapılmadı (`origin/main` ve `origin/ceyhun` boş).
- Ekip dışı öğretmenden 2 yeni kişisel veri içermeyen kaynak, fiziksel baskı ve süreli ekip provası yapılmadı.
