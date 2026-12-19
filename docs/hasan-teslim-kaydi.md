# PAYDA V4 · Hasan teslim kaydı (Rehber s.35)

Tarih: 19 Aralık 2026 · Dal: `hasan` · Depo: `seydamolla/payda`

> Durum değerleri rehber s.35'e göre yalnızca **`geçti`**, **`kaldı`** veya **`denenmedi`** olarak yazılmıştır. Yerel/sentetik kanıt, gerçek model veya fiziksel baskı yerine geçmez.

## Özet tablo

| Alan | Durum | Kanıt / not |
|---|---|---|
| Karşılaştırılan kaynaklar (sentetik) | geçti | 6 dersten 3'er kaynak = 18 kaynak × 2 sürüm (36 temiz + 36 bozulma). Ekip dışı öğretmenden alınan 2 yeni gerçek kaynak **eksik**. |
| Gerçek öğretmen / model kaynakları (20×2) | denenmedi | Talha'nın yerel AI servisi ve gerçek model JSON çıktısı henüz bağlı değil. |
| Kritik hata (45 → 54 ve 13 → 14) | geçti | `tests/test_fidelity.py` ve `tests/test_v4_contract.py` ile kaynak, soru, yönerge ve öğretmen anahtarı mutasyonları yakalanıyor. |
| Yanlış engel (sentetik küme) | geçti | `false_blocks: 0 / 36 (%0,0)` — yalnızca `examples/quality_dataset.json` kümesi için geçerli. |
| Kaçırılan hata (sentetik küme) | geçti | `missed: 0 / 36 (%0,0)`, `wrong_severity: 0 / 36` — bozulmalar yalnızca `adapted_text` alanında. |
| Ayrı cevap anahtarı | geçti | `tests/test_output.py` ve canlı Quality Lab HTTP testinde öğrenci PDF ve tahta çıktısında cevap sızıntısı görülmedi. |
| Baskı kontrolü (yazılım PDF) | geçti | A4 boyut, Türkçe karakterler, kareli matematik alanı, geniş satır aralığı ve 18×1 + 6×2 = **30 sayfa** sıralı baskı geçti. |
| Fiziksel baskı kontrolü | denenmedi | Yazıcıdan fiziksel çıktı alınmadı. |
| Tahta çıktısı (veri ve yerel önizleme) | geçti | `board_content` ve Quality Lab tahta diyaloğu yalnızca öğrenci alanlarını döndürüyor. |
| Tahta çıktısı (Ceyhun canlı ekranı) | denenmedi | `origin/ceyhun` dalı henüz boş (`d73c395`). |
| Merkezi backend ve DB onay kilidi | denenmedi | Merkezi backend ve veritabanında 409/422 sürüm çatışması testleri proje sahibiyle yapılacak. |
| Mobil bulgu dönüşümü | geçti | `origin/talha` (`d6644d2`) bulgu şeması için `backend/quality/mobile.py` ve `tests/test_mobile_findings.py` geçti. |

## Sentetik veri seti kırılımı (`tests.test_quality_dataset`)

| Ders | Temiz | Bozulma | Yanlış engel | Kaçırılan | Yanlış seviye |
|---|---:|---:|---:|---:|---:|
| Görsel Sanatlar | 6 | 6 | 0 | 0 | 0 |
| Matematik | 6 | 6 | 0 | 0 | 0 |
| Meslek | 6 | 6 | 0 | 0 | 0 |
| Tarih | 6 | 6 | 0 | 0 | 0 |
| Türkçe | 6 | 6 | 0 | 0 | 0 |
| İngilizce | 6 | 6 | 0 | 0 | 0 |
| **Toplam** | **36** | **36** | **0** | **0** | **0** |

Hata türü kırılımı: `number=16`, `unit=8`, `date=6`, `negation=6`.
Alan kırılımı: `adapted_text=36` (soru, yönerge ve cevap alanı bozulmaları ayrıca `tests/test_fidelity.py` ve `tests/test_v4_contract.py` ile doğrulanıyor).

## Yerel performans ölçümü (`tests.benchmark_quality`, 7 döngü)

Ortam: Python 3.12.16 · Windows 10

| İşlem | Medyan (ms) | p95 (ms) | Not |
|---|---:|---:|---|
| Doğrulama (`clean`) | 2.137 | 4.657 | `examples/library.json` |
| Doğrulama (`45 → 54` soru) | 2.034 | 2.102 | `BLOCKED` |
| Doğrulama (`13 → 14` anahtar) | 1.701 | 1.725 | `BLOCKED` |
| Tek sayfa PDF üretimi | 10.485 | 25.468 | 1 sayfa |
| Karışık `18 + 6` PDF üretimi | 44.502 | 55.783 | 24 sayfa (tek sayfalık örnekle) |

## Quality Lab canlı doğrulama (`lab.server`)

- `Quality-Lab.cmd` → `http://127.0.0.1:8765` (yalnızca yerel geliştirme aracı; onay veya kalıcı kayıt yok).
- `/student_pdf` (`75550` bayt) ve `/teacher_key` (`75427` bayt) gerçek `%PDF` döndürüyor, her ikisinde `ONAYSIZ` etiketi var; `13 kitap` yalnızca öğretmen anahtarında yer alıyor.
- Engel (`45 → 54`) durumunda `/student_pdf`, `/teacher_key` ve `/board` uçları `422` ile reddediliyor.
- Yabancı `Host`/`Origin`, yanlış `Content-Type`, bozuk JSON, 256 KB üstü gövde, geçersiz `Content-Length` ve desteklenmeyen glif (`\U0010FFFF`) için beklenen `403` / `413` / `422` kodları ve CSP başlığı doğrulandı.

## 02:10–02:45 jüri demosu kontrol listesi

1. Kaynakta `45` kitabın yer aldığını göster (`Kütüphanede iki hafta`).
2. `Hatalı soru · 45 → 54` senaryosunu aç, `BLOCKED` uyarısını ve kaynak satırını (`B1 · Satır 1`) göster.
3. Önizleme ve PDF indirme düğmelerinin kilitlendiğini göster.
4. `54` değerini `45` olarak düzeltip yeniden kontrol et; `READY` sonucunu göster.
5. `Öğrenci çalışma kâğıdı` PDF'sini aç (cevap yok, `ONAYSIZ` etiketli).
6. `Öğretmen anahtarı` PDF'sini ve `Tahta görünümü`nü ayrı göster.

## Bilinen eksikler ve ekip bağımlılıkları

- Talha'dan gerçek yerel AI JSON çıktıları alınmadı (`feat/ai-engine` yerine şu an `origin/talha` dalında mobil iskelet var).
- Merkezi backend, veritabanı tabanlı sürüm kilidi (409/422) ve Ceyhun'un tam uygulama entegrasyonu henüz yapılmadı (`origin/main` ve `origin/ceyhun` boş).
- Ekip dışı öğretmenden 2 yeni kişisel veri içermeyen kaynak henüz eklenmedi.
- İki sürümün fiziksel baskısı ve süreli ekip provası yapılmadı.
