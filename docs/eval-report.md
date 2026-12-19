# PAYDA Değerlendirme Raporu (`eval_v2`)

> **Not:** Bu rapor tamamen ekip tarafından yazılmış **sentetik doğrulama verileri** kullanılarak oluşturulmuştur. Gerçek bir öğretmen pilotu veya gerçek model çıktısı **değildir**. Kişisel veri içermez.

## Genel Özet

| Metrik | Değer |
|---|---:|
| Kaynak sayısı | 18 |
| Mutasyon tanımı sayısı | 75 |
| Temiz varyant değerlendirmesi | 36 |
| Hatalı engel (`false_blocks`) | 0 |
| Temiz varyant öğretmen incelemesi (`clean_review`, hata değildir) | 12 |
| Toplam mutasyon değerlendirmesi | 127 |
| Yakalanan — `BLOCKED` | 99 |
| Yakalanan — `REVIEW` | 28 |
| Kaçırılan (`missed`) | 0 |
| Yanlış önem derecesi (`wrong_severity`) | 0 |
| Yanlış kabul oranı (`false_accept_rate`) | 0.0% |
| Yanlış ret oranı (`false_reject_rate`) | 0.0% |

## Kırılımlar

### Ders Bazında

| Ders | Temiz | Hatalı Engel | İnceleme (Temiz) | Mutasyon | Engel | İnceleme | Kaçırılan | Yanlış Seviye | Yanlış Kabul Oranı |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Görsel Sanatlar | 6 | 0 | 2 | 22 | 16 | 6 | 0 | 0 | 0.0% |
| Matematik | 6 | 0 | 4 | 24 | 24 | 0 | 0 | 0 | 0.0% |
| Meslek | 6 | 0 | 0 | 22 | 16 | 6 | 0 | 0 | 0.0% |
| Tarih | 6 | 0 | 4 | 19 | 13 | 6 | 0 | 0 | 0.0% |
| Türkçe | 6 | 0 | 2 | 21 | 11 | 10 | 0 | 0 | 0.0% |
| İngilizce | 6 | 0 | 0 | 19 | 19 | 0 | 0 | 0 | 0.0% |

### Alan Bazında

| Alan | Temiz | Hatalı Engel | İnceleme (Temiz) | Mutasyon | Engel | İnceleme | Kaçırılan | Yanlış Seviye | Yanlış Kabul Oranı |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| adapted_text | 0 | 0 | 0 | 86 | 58 | 28 | 0 | 0 | 0.0% |
| answer | 0 | 0 | 0 | 14 | 14 | 0 | 0 | 0 | 0.0% |
| hint | 0 | 0 | 0 | 12 | 12 | 0 | 0 | 0 | 0.0% |
| instruction | 0 | 0 | 0 | 6 | 6 | 0 | 0 | 0 | 0.0% |
| prompt | 0 | 0 | 0 | 9 | 9 | 0 | 0 | 0 | 0.0% |

### Mutasyon Türü Bazında

| Tür | Temiz | Hatalı Engel | İnceleme (Temiz) | Mutasyon | Engel | İnceleme | Kaçırılan | Yanlış Seviye | Yanlış Kabul Oranı |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| answer_leak | 0 | 0 | 0 | 15 | 15 | 0 | 0 | 0 | 0.0% |
| date | 0 | 0 | 0 | 15 | 15 | 0 | 0 | 0 | 0.0% |
| negation | 0 | 0 | 0 | 28 | 0 | 28 | 0 | 0 | 0.0% |
| number | 0 | 0 | 0 | 31 | 31 | 0 | 0 | 0 | 0.0% |
| unit | 0 | 0 | 0 | 24 | 24 | 0 | 0 | 0 | 0.0% |
| wrong_result | 0 | 0 | 0 | 14 | 14 | 0 | 0 | 0 | 0.0% |

### Varyant Bazında

| Varyant | Temiz | Hatalı Engel | İnceleme (Temiz) | Mutasyon | Engel | İnceleme | Kaçırılan | Yanlış Seviye | Yanlış Kabul Oranı |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| guided | 18 | 0 | 6 | 66 | 52 | 14 | 0 | 0 | 0.0% |
| standard | 18 | 0 | 6 | 61 | 47 | 14 | 0 | 0 | 0.0% |

## Kaçırılan veya Yanlış Önem Dereceli Vakalar

Kaçırılan veya yanlış önem dereceli vaka yok.

## Temiz Varyantta Öğretmen İncelemesine (`REVIEW`) veya Engele Düşenler

| Kaynak | Ders | Varyant | Durum | Bulgular |
|---|---|---|---|---|
| `mat_library` | Matematik | `standard` | `REVIEW` | REVIEW:CONCEPT_MISSING@concepts[0], REVIEW:CONCEPT_MISSING@concepts[1] |
| `mat_library` | Matematik | `guided` | `REVIEW` | REVIEW:CONCEPT_MISSING@concepts[0], REVIEW:CONCEPT_MISSING@concepts[1] |
| `mat_unit_conv` | Matematik | `standard` | `REVIEW` | REVIEW:CONCEPT_MISSING@concepts[1] |
| `mat_unit_conv` | Matematik | `guided` | `REVIEW` | REVIEW:CONCEPT_MISSING@concepts[1] |
| `tr_recycling` | Türkçe | `standard` | `REVIEW` | REVIEW:SEMANTIC_CAUSAL@answers.q1 |
| `tr_recycling` | Türkçe | `guided` | `REVIEW` | REVIEW:SEMANTIC_CAUSAL@answers.q1 |
| `tar_tbmm` | Tarih | `standard` | `REVIEW` | REVIEW:GOAL_DRIFT@goal |
| `tar_tbmm` | Tarih | `guided` | `REVIEW` | REVIEW:GOAL_DRIFT@goal |
| `tar_alphabet` | Tarih | `standard` | `REVIEW` | REVIEW:GOAL_DRIFT@goal |
| `tar_alphabet` | Tarih | `guided` | `REVIEW` | REVIEW:GOAL_DRIFT@goal |
| `gs_mosaic` | Görsel Sanatlar | `standard` | `REVIEW` | REVIEW:CONCEPT_MISSING@concepts[1] |
| `gs_mosaic` | Görsel Sanatlar | `guided` | `REVIEW` | REVIEW:CONCEPT_MISSING@concepts[1] |

---

## PDF ve Tahta Kalite Güvence (PyMuPDF / `fitz`)

| Metrik | Değer |
|---|---:|
| Kaynak sayısı | 18 |
| Kontrol edilen PDF | 72 |
| Kontrol edilen tahta JSON | 36 |
| Kullanılan fontlar | Arial-BoldMT, ArialMT |
| Gömülü fontlar | Arial-BoldMT, ArialMT |
| T04 toplu baskı (18+6) sayfa sayısı (`eval_v2` / `library.json`) | 24 / 24 |
| T04 sıra doğrulaması | Başarılı |
| Toplam hata | 0 |
