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
| Yakalanan — `BLOCKED` | 89 |
| Yakalanan — `REVIEW` | 30 |
| Kaçırılan (`missed`) | 8 |
| Yanlış önem derecesi (`wrong_severity`) | 10 |
| Yanlış kabul oranı (`false_accept_rate`) | 6.3% |
| Yanlış ret oranı (`false_reject_rate`) | 0.0% |

## Kırılımlar

### Ders Bazında

| Ders | Temiz | Hatalı Engel | İnceleme (Temiz) | Mutasyon | Engel | İnceleme | Kaçırılan | Yanlış Seviye | Yanlış Kabul Oranı |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Görsel Sanatlar | 6 | 0 | 2 | 22 | 13 | 6 | 3 | 3 | 13.6% |
| Matematik | 6 | 0 | 4 | 24 | 22 | 1 | 1 | 2 | 4.2% |
| Meslek | 6 | 0 | 0 | 22 | 15 | 6 | 1 | 1 | 4.5% |
| Tarih | 6 | 0 | 4 | 19 | 10 | 7 | 2 | 3 | 10.5% |
| Türkçe | 6 | 0 | 2 | 21 | 11 | 10 | 0 | 0 | 0.0% |
| İngilizce | 6 | 0 | 0 | 19 | 18 | 0 | 1 | 1 | 5.3% |

### Alan Bazında

| Alan | Temiz | Hatalı Engel | İnceleme (Temiz) | Mutasyon | Engel | İnceleme | Kaçırılan | Yanlış Seviye | Yanlış Kabul Oranı |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| adapted_text | 0 | 0 | 0 | 86 | 58 | 28 | 0 | 0 | 0.0% |
| answer | 0 | 0 | 0 | 14 | 12 | 0 | 2 | 2 | 14.3% |
| hint | 0 | 0 | 0 | 12 | 12 | 0 | 0 | 0 | 0.0% |
| instruction | 0 | 0 | 0 | 6 | 3 | 0 | 3 | 3 | 50.0% |
| prompt | 0 | 0 | 0 | 9 | 4 | 2 | 3 | 5 | 33.3% |

### Mutasyon Türü Bazında

| Tür | Temiz | Hatalı Engel | İnceleme (Temiz) | Mutasyon | Engel | İnceleme | Kaçırılan | Yanlış Seviye | Yanlış Kabul Oranı |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| answer_leak | 0 | 0 | 0 | 15 | 14 | 0 | 1 | 1 | 6.7% |
| date | 0 | 0 | 0 | 15 | 12 | 1 | 2 | 3 | 13.3% |
| negation | 0 | 0 | 0 | 28 | 0 | 28 | 0 | 0 | 0.0% |
| number | 0 | 0 | 0 | 31 | 31 | 0 | 0 | 0 | 0.0% |
| unit | 0 | 0 | 0 | 24 | 20 | 1 | 3 | 4 | 12.5% |
| wrong_result | 0 | 0 | 0 | 14 | 12 | 0 | 2 | 2 | 14.3% |

### Varyant Bazında

| Varyant | Temiz | Hatalı Engel | İnceleme (Temiz) | Mutasyon | Engel | İnceleme | Kaçırılan | Yanlış Seviye | Yanlış Kabul Oranı |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| guided | 18 | 0 | 6 | 66 | 50 | 14 | 2 | 2 | 3.0% |
| standard | 18 | 0 | 6 | 61 | 39 | 16 | 6 | 8 | 9.8% |

## Kaçırılan veya Yanlış Önem Dereceli Vakalar

| Kaynak | Ders | Varyant | Alan | Tür | Beklenen | Gerçek | Önce | Sonra |
|---|---|---|---|---|---|---|---|---|
| `mat_discount` | Matematik | `standard` | `prompt` | `unit` | `BLOCKED` | `REVIEW` | 120 TL fiyat üzerinden | 120 USD fiyat üzerinden |
| `mat_unit_conv` | Matematik | `standard` | `instruction` | `unit` | `BLOCKED` | `REVIEW` | Parkur bilgilerini incele | 3 m parkur bilgisini incele |
| `tar_cumhuriyet` | Tarih | `standard` | `prompt` | `answer_leak` | `BLOCKED` | `READY` | hangi tarihte ilan edildi? | 29 Ekim 1923 tarihinde mi ilan edilmedi? |
| `tar_tbmm` | Tarih | `guided` | `instruction` | `date` | `BLOCKED` | `REVIEW` | Metindeki iki tarihi sıraya koy. | 23 Nisan 1921 tarihini temel alarak incele. |
| `tar_alphabet` | Tarih | `standard` | `prompt` | `date` | `BLOCKED` | `REVIEW` | hangi amaçla açıldı? | 1 Kasım 1929 sonrasında hangi amaçla açıldı? |
| `en_trip` | İngilizce | `standard` | `prompt` | `unit` | `BLOCKED` | `READY` | along the river trail? | if the walk is 3 m long? |
| `mes_electric` | Meslek | `standard` | `instruction` | `unit` | `BLOCKED` | `READY` | malzeme listesini inceleyip | 15 cm kablo bilgisini inceleyip |
| `gs_mosaic` | Görsel Sanatlar | `standard` | `answer` | `wrong_result` | `BLOCKED` | `REVIEW` | 6 | 8 |
| `gs_mosaic` | Görsel Sanatlar | `guided` | `answer` | `wrong_result` | `BLOCKED` | `REVIEW` | 6 | 8 |
| `gs_exhibition` | Görsel Sanatlar | `standard` | `prompt` | `date` | `BLOCKED` | `READY` | hangi tarihte açıldı? | 14 Haziran 2025 tarihinde mi açıldı? |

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

### Uyarılar

| Uyarı | Adet |
|---|---:|
| `unused_unembedded_font_resource` | 72 |

- `unused_unembedded_font_resource` — `mat_library:standard:student_pdf`: PDF lists unembedded unused font resource 'Helvetica'
- `unused_unembedded_font_resource` — `mat_library:standard:answer_key_pdf`: PDF lists unembedded unused font resource 'Helvetica'
- `unused_unembedded_font_resource` — `mat_library:guided:student_pdf`: PDF lists unembedded unused font resource 'Helvetica'
