# PAYDA · Talha teslim kaydı · 19 Aralık 2026

Dal `fix/talha`. Başlangıç `abfa1ae`. Hasan’ın `bf98124`, `fca6aa7`, `609887f` commit’leri dahildir. Bağımsız ekip incelemesi bekleniyor.

## T1–T3 · Üretim ve yayımlama

- T1 · `bf98124`, `5c8b500`. 100 TL’ye %20 zam ve yeni fiyat üzerinden %20 indirimde indirim tutarına 96 TL kabul ediliyordu. Şimdi indirim 24 TL, son fiyat 96 TL, net azalma 4 TL. Belirsiz hedef otomatik hesapla doğrulanmaz. Üç ana sorunun AI anahtarları farklı olmalı. Sade ikiz ilk anahtarı paylaşır.
- T2 · `fca6aa7`, `5c8b500`. Kaynaksız soruya ilk blok atanıyordu. Boş, bilinmeyen veya ilgisiz tek blokta onarım denenir. Sonuç düzelmezse kaynak bağı boş ve bulgu engelleyici kalır. Geçerli ikinci blok korunur. Sözcük veya sayı örtüşmesi tek başına anlam doğruluğunu kanıtlamaz.
- T3 · `fca6aa7`, `5c8b500`. Tüm sorular kilitliyken kavram ve soru üretimi atlanır. Tek kilitli soruda bir soru, sıfır üretim çağrısı ve öğretmen PDF’sinde 25 puan doğrulandı. Kısmi yenilemede değişmeyen anahtar kimliğiyle taşındı.
- Testler `tests/test_percent_targets.py`, `tests/test_diagnostic_regressions.py`, `backend/tests/test_talha_generation.py` ve `tests/test_tutor_tags.py`.

## T4–T7 · Mobil

- T4 ve T5 · `6bad3de`, `6965aa8`. A taslağı B’ye gönderilemiyor. Kaynak yazma ve üretim öncesi tam taslak eşitleniyor. 409, kopma, eksik sunucu yanıtı ve yeni yerel düzenleme testlerinde taslak korundu. Yeniden açma bellek deposunda yeni bir store örneğiyle sınandı. Uygulama içi uçtan uca cihaz testi yapılmadı.
- T6 · Mobil API yalnızca 127.0.0.1 üzerinde çalıştırıldı. USB ile yetkilendirilmiş fiziksel Android ve Pixel 7 Pro API 35 emülatöründe geçici `adb reverse tcp:8000 tcp:8000` üzerinden `GET /api/v1/projects` isteği 200 döndü. Deneme bitince yönlendirme kaldırıldı. Fiziksel telefonda bu yöntem bilgisayarla USB bağlantısı gerektirir. Üretim APK’sı yenilenmedi.
- T7 · Mobilde kırpılmış 4 ve 801 karakterlik hedefler HTTP isteği göndermedi. 5 ve 800 karakter doğru içerikle gönderildi. Sunucu sınırının S6 ile aynı olması gerekir.
- `npm.cmd --prefix mobile run lint`, `npm.cmd --prefix mobile run typecheck` ve `npm.cmd --prefix mobile test` geçti. 15 mobil test başarılı.

## T8 · Canlı yerel model

`dce17dc` üzerinde `qwen2.5-coder:7b` kullanıldı. Her satır, hazır örnek çağrılmadan öğretmen taslağı uç noktasında yapılan tek bir ölçümdür. Girdiler öğretmenin hazırladığı örnek soruları ve bazı derslerde seçenekleri içeriyordu. Süreler soğuk başlangıç garantisi değildir.

| Ders | Kaynak özeti | İlk / takip / yeni uygulama yanıtları | Son ölçüm |
| --- | --- | --- | --- |
| Matematik | 200 TL’nin %20’si, 100 TL’nin %15’i, 300 TL’nin %10’u | 40 TL / 15 TL / 30 TL | 18,45 sn |
| Türkçe | Konuk, sene ve yanıt sözcüklerinin eş anlamı | Misafir / Yıl / Cevap | 18,02 sn |
| Tarih | Cumhuriyetin ilanı, Meclisin açılışı ve Samsun’a çıkış | 1923 / 1920 / 1919 | 17,47 sn |

İlk denemelerde matematikte sayı kontrolü (29,90 sn), Türkçede aynı soru (15,77 sn), tarihte aynı soru (16,01 sn) nedeniyle 422 döndü. Sonraki bir tarih denemesinde güvenlik filtresi metni reddetti (20,06 sn). Ayrı sadeleştirme çağrısı ve doğrulama eklendi. Serbest okuma metinlerinde hatalı işlem ipuçları görüldüğü için model artık sınırlı okuma adımlarını ve konuya uygun olası yanılgıları seçiyor.

Etiketler öğretmen önerisidir. Son provada bazı seçeneklerde gerekçe tekrarlandı. Tarih sorusundaki “hangi yılında” ifadesini yayımlamadan önce “hangi yıl” olarak düzeltin. Taslakların gerçek öğretmen onayı henüz yok.

## Son kontrol

527 Python testi geçti. Türkçe Tesseract paketi bulunmadığı için gerçek OCR testi atlandı. Windows ortam değişkeni sınırına takılan uzun bayt dizisinin yalnızca pytest parametre adı bellekte kısaltıldı. Test verisi değiştirilmedi. Bir PyMuPDF kullanım uyarısı var.
