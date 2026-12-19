# PAYDA kalite kontrolleri

## Yayın kararı

- **H1** Kaynaklı atölye yayınında `project_id` ve `project_rev` gönderilir. Her alıntı, ilgili projenin dahil edilmiş ve onaylanmış bloklarında aranır. Sade soru ilk sorunun kaynağını devralabilir. Eski kaynaksız dersler desteklenir. Web tarafında tek alıntılı eski şablonlarda yalnızca kaynak ve metin eşleşmesi aranır. Çoklu alıntılarda her alıntı için konu bağı da aranır.
- **H2** Tanınan işlem kalıplarında kesir, ondalık, yüzde, ardışık değişim, birim, para birimi, eşdeğer seçenek ve çözüm sonucu kontrol edilir. Serbest metinli her problemin matematiksel olarak çözüldüğü varsayılmamalıdır.
- **H3 ve H4** Sadeleştirme, takip, transfer, yanılgı, ipucu, tekrar ve dil kontrolleri ders doğrulamasında çalışır. Kesin hatalar öğretmen onayıyla geçilemez. Sözcük ve konu benzerliğine dayalı kontroller anlamı kesin olarak kanıtlamaz. Belirsiz bulgular öğretmen incelemesine gider.
- Anlamsal karşılaştırma için uygulama başlatılırken `app.state.question_similarity` alanına iki metinden kosinüs puanı üreten bir fonksiyon bağlanabilir. `app.state.question_similarity_threshold` varsayılanı 0,94'tür. Bu değer yalnızca inceleme uyarısı içindir. Model bağlı değilken yerel kurallar çalışır.

## H5 ölçümü

Altı dersten 30 sentetik kaynak ve 60 soru çifti kullanıldı. Geliştirme kümesinde 18 kaynak ve 36 çift, ayrı test kümesinde 12 kaynak ve 24 çift var. Eşik yalnızca geliştirme kümesinde dengeli hata oranına göre seçildi.

| Yöntem | Eşik | Testte kaçan tekrar | Yanlışlıkla tekrar sayılan farklı soru |
| --- | ---: | ---: | ---: |
| Sözcük Jaccard | 0 | 0/12 (%0) | 12/12 (%100) |
| Türkçe BERT | 0,875209 | 6/12 (%50) | 5/12 (%41,7) |

Yerel deneyde `dbmdz/bert-base-turkish-cased@b6e1de16` modelinin son katmanındaki dolgu dışındaki belirteçlerin ortalaması alındı. Özel belirteçler dahil edildi. 90 farklı soru ve 1077 belirteç için tek CPU ölçümü 11,685 saniye sürdü. Model yükleme ve belirteçlere ayırma süresi hariçtir. Bu küçük deney otomatik yayın engeli için yeterli güven vermiyor. Qwen embedding modeli ölçülmedi.

Kayıtlı puanlardan raporu yeniden üretmek için proje kökünde çalıştırın.

```sh
python -m tests.hasan_eval --embedding-scores examples/hasan_bert_scores.json
```

Bağımsız değerlendirme için öğretmen her çiftin kaynak metnini ve iki soruyu görmeli. Beklenen etiketi ve model puanını gizleyin. Aynı bilgi ve işlemi soran çiftlere `duplicate`, farklı bir beceri veya bilgi isteyenlere `distinct` verin. Tüm çift kimliklerini içeren bir JSON hazırlayın. Biçim örneği aşağıdadır.

```json
{"labels": {"mat-01-1": "duplicate", "mat-01-2": "distinct"}}
```

```sh
python -m tests.hasan_form ogretmen.csv
# Öğretmen sadece Etiket sütununu doldurur ve UTF-8 CSV olarak kaydeder.
python -m tests.hasan_form ogretmen.csv --save-labels ogretmen.json
python -m tests.hasan_eval --embedding-scores examples/hasan_bert_scores.json --human-labels ogretmen.json
```

Gerçek öğretmen etiketleri henüz sağlanmadı. Tablodaki sonuçlar sentetik etiketlere göredir.
