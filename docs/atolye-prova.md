# PAYDA atölye provası

[Öğretmen, iki öğrenci ve rapor kaydı](atolye-prova.mp4) · [Atölyeyi aç](http://127.0.0.1:8231/atolye/)

## Hazır yüzde örneği

1. Ortak sunucuyu `start.ps1` ile çalıştır. Öğretmen ekranında **Hazır yüzde örneğini kullan** seçeneğini aç. 8-A adını gir, soruları incele, onayla ve yayımla. Kod her yayında yenilenir. Videodaki prova sınıfı silindi.
2. Öğretmen sekmesini açık tut. Ayrı tarayıcı oturumlarında kodla katıl. Telefon için ana sayfadaki **Telefonda aç** üzerinden QR ile eşleş. Aynı sekmede **Öğrenme atölyesi** bağlantısına dokun. Öğrenci kodunu gir. QR eşleşmesi ağ erişimi, etkinlik kodu ise sınıfa katılım içindir.
3. Her iki öğrenci için de **Eminim** seç. Tablodaki cevapları seçenek metnine göre işaretle. Seçeneklerin sırası değişir.
4. İlk öğrenci bitirdiğinde raporu yenile. İki oturum başlamış, biri tamamlanmış olmalı. İkinci öğrenci bitirince tekrar yenile. İki tamamlanan oturum, her destek yolunda bir oturum ve son soruda iki doğru görünmeli. Prova sonunda sınıfı sil.

| Oturum | İlk soru | Takip sorusu | Önerilen destek | Yeni soru |
| --- | --- | --- | --- | --- |
| Android profili | 100 TL | 30 TL | Yöntem | 198 TL |
| iPhone profili | 100 TL | 15 TL | Temel bilgi | 198 TL |

Kayıt, hazır örnekle gerçek yerel API üzerinde çalışan iki ayrı tarayıcı oturumunu gösterir. Destek, o anki yanıtlara dayalı bir öneridir. Raporun birimi oturumdur. Telefon kontrolleri Chrome ve WebKit cihaz profilleriyle yapıldı.

## PDF ve canlı taslak denemesi

İki sayfalık metin katmanlı PDF’den çıkan metin düzenlendi. Tarayıcının gönderdiği kaynak ve hedef, formdaki değerlerle karşılaştırıldı. Boş TXT, bozuk PDF ve başarısız model isteğinde önceki metin korundu.

Yerel `qwen3:4b-instruct` ile aynı kaynakta iki tarayıcı isteği 42,2 ve 32,5 saniye sürdü. Süreler bilgisayara ve modelin durumuna bağlı. İlk isteğin soğuk başlangıç olduğu doğrulanmadı.

| Kontrol | Beklenen | İlk taslak | İkinci taslak |
| --- | --- | --- | --- |
| 200 TL, %20 zam ve %10 indirim | 216 TL | 216 | 216 |
| 100 TL, %10 zam ve %5 indirim | 104,50 TL | 105 | 99 |
| 300 TL, %15 zam ve %10 indirim | 310,50 TL | 331,5 | 348 |

İkinci taslakta son açıklama 310,5 sonucunu içerirken cevap anahtarı 348 idi. Öğretmen ekranında sorular, anahtarlar, açıklamalar ve destekler düzeltildi. Düzeltilen taslak yayımlandı ve rapor açıldı. Talha’nın model doğrulaması tamamlanana kadar sunum için hazır örnek önerilir. Şeyda’nın birleşik provasında güncel rapor alanlarını ve Hasan’ın son karar kurallarını tekrar denetleyin.

## Tekrar çalıştırma

Python ortamında `requirements-dev.txt`, Node ortamında Playwright ile Chrome ve WebKit gerekir. Yerel ortak sunucuyu çalıştırıp depo kökünde aşağıdaki komutları kullan.

```powershell
python -m pytest -q tests/test_workshop_phone.py tests/test_phone.py tests/test_workshop.py
node tests/workshop.cjs
python -m tests.mobile
```

`PAYDA_PYTHON` PDF testi için Python yolunu, `PAYDA_WORKSHOP` atölye adresini değiştirir. `PAYDA_LIVE=1` yalnızca canlı PDF üretimini dener. Yayımlamadan önce taslağı kontrol et. `PAYDA_RECORD` klasör yolu verildiğinde hazır örneğin üç ham tarayıcı kaydını ve zamanlarını saklar. Prova kayıtlarında gerçek öğrenci verisi kullanma.
