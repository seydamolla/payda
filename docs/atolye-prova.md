# PAYDA atölye provası

[Eski sürümün iki oturumlu kaydı](atolye-prova.mp4) · [Atölyeyi aç](http://127.0.0.1:8231/atolye/)

## Kaynaktan ders üretimi

1. Yerel Ollama modelini ve `start.ps1` ile sunucuyu çalıştır. Öğretmen ekranında kaynak metni ve hedefi gir. **Yapay zekâ ile hazırla** düğmesine bas. Taslağı incele ve onayla. Model yanıt vermezse hazır derse geçilmez.
2. Öğretmen sekmesini açık tut. Ayrı tarayıcı oturumlarında kodla katıl. Telefon için ana sayfadaki **Telefonda aç** üzerinden QR ile eşleş. Aynı sekmede **Öğrenme atölyesi** bağlantısına dokun. Öğrenci kodunu gir. QR eşleşmesi ağ erişimi, etkinlik kodu ise sınıfa katılım içindir.
3. Üç oturumda ilk soruyu yanlış yanıtla. Birinde sade soruyu doğru yanıtla. Diğer ikisinde sade soruyu yanlış yanıtlayıp ön bilgi sorusunu birinde doğru, diğerinde yanlış yanıtla.
4. Raporda okuma, yöntem ve temel bilgi yollarını kontrol et. Prova sonunda sınıfı sil.

## Model taslağını yayımlamadan önce

İlk soruyla sade sorunun aynı bilgiyi ölçtüğünü kontrol et. Sayılar, birimler ve işlemler korunmalı. Her yanlış seçeneğin yanındaki etiketi ve öğretmen notunu incele. Yanılgı açıklamaları öğretmenin değerlendireceği önerilerdir.

Birden fazla soru işareti veya soru metninde tekrar eden bir seçenek listesi algılanırsa form uyarı gösterir. Örneğin model yüzde hesabına bir ana düşünce sorusu ekleyebilir. Gereksiz metni kaldır, seçenekleri ve cevap anahtarını tekrar kontrol et. Doğrudan yüzde hesabında üç seçeneği de `40 TL` gibi tutarlar halinde yaz. İlk ve sade soruda aynı sırayı ve etiketleri koru. Form düzenleme yaptığında önceki onayı kaldırır.

## Önceki sürümde PDF ve canlı taslak denemesi

İki sayfalık metin katmanlı PDF’den çıkan metin düzenlendi. Tarayıcının gönderdiği kaynak ve hedef, formdaki değerlerle karşılaştırıldı. Boş TXT, bozuk PDF ve başarısız model isteğinde önceki metin korundu.

Yerel `qwen3:4b-instruct` ile aynı kaynakta iki tarayıcı isteği 42,2 ve 32,5 saniye sürdü. Süreler bilgisayara ve modelin durumuna bağlı. İlk isteğin soğuk başlangıç olduğu doğrulanmadı.

| Kontrol | Beklenen | İlk taslak | İkinci taslak |
| --- | --- | --- | --- |
| 200 TL, %20 zam ve %10 indirim | 216 TL | 216 | 216 |
| 100 TL, %10 zam ve %5 indirim | 104,50 TL | 105 | 99 |
| 300 TL, %15 zam ve %10 indirim | 310,50 TL | 331,5 | 348 |

İkinci taslakta son açıklama 310,5 sonucunu içerirken cevap anahtarı 348 idi. Öğretmen ekranında sorular, anahtarlar, açıklamalar ve destekler düzeltildi. Düzeltilen taslak yayımlandı ve rapor açıldı. Şeyda’nın birleşik provasında güncel rapor alanlarını ve Hasan’ın son karar kurallarını tekrar denetleyin.

## Tekrar çalıştırma

Python ortamında `requirements-dev.txt`, Node ortamında Playwright ile Chrome ve WebKit gerekir. Test için ayrı bir yerel veritabanıyla ortak sunucuyu çalıştır. Kuyruk testleri yeni proje kayıtları oluşturur. Komutları depo kökünde çalıştır.

```powershell
python -m pytest -q tests/test_workshop_phone.py tests/test_phone.py tests/test_workshop.py
node tests/workshop.cjs
node tests/storage.cjs
node tests/queue.cjs
python -m tests.mobile
```

`PAYDA_PYTHON` PDF testi için Python yolunu, `PAYDA_BASE_URL` ana web adresini ve `PAYDA_WORKSHOP` atölye adresini değiştirir. `PAYDA_SHOTS` ile ekran görüntülerinin klasörünü belirle. `PAYDA_RECORD` klasör yolu verildiğinde test senaryosunun üç ham tarayıcı kaydı ve zamanları saklanır. Gerçek öğrenci verisi kullanma.

- `tests/workshop.cjs` 360 ve 1280 pikselde öğretmen onayı, katılım, ses olayları, rapor ve silmeyi sınar. Genişletilmiş taslak için örnek yanıt kullanılır. Ses olayları tarayıcıda canlandırılır. Dört aşamalı rapor testi gerçek sınıf API’sini kullanır.
- Canlı genişletilmiş taslağı denemek için Ollama ve yeni atölye API’siyle çalışan geçici bir test sunucusu kullan. PowerShell’de `$env:PAYDA_LIVE = "extended"` ayarından sonra `node tests/workshop.cjs` çalıştır. Test üç örnek yüzde sorusundan taslak ister. Form uyarı gösterirse test, bilinen matematik sorularındaki öğretmen düzeltmesini canlandırır. Etiketleri ve seçenek sırasını denetler, öğretmen notu ile okuma desteğini değiştirir ve test sınıfı açar. Öğrenci ilk soruyu yanlış, sade soruyu doğru yanıtlar. Test okuma desteğini ve raporu kontrol edip sınıfı siler. Model doğrulaması başarısız olursa test hata verir. Diğer testlere dönmek için `Remove-Item Env:PAYDA_LIVE` kullan.
- Aşama dağılımını zorunlu tutmak için `$env:PAYDA_REQUIRE_STEPS = "1"` ayarıyla `node tests/workshop.cjs` çalıştır. Bu testte bir oturum ilk yanlışta bırakılır, diğeri dört yanlışla tamamlanır. İlk soruda 2, sadeleştirilmiş soruda 1, tanılayıcı soruda 1, pekiştirme sorusunda 1 etiketli yanlış beklenir. Veri gelmeyen aşamalar boş görünür. Eski sunucuda bu ayar olmadan yalnızca ilk soru gösterilir.
- `tests/queue.cjs` sunucudan 409 ve 422 yanıtlarını alır. İptal, süre aşımı ve model yokluğu için iş yanıtlarını canlandırır. `PAYDA_LIVE=1` ile aynı dosya yerel modelden gerçek revizyon ister. Bu ayarla `tests/workshop.cjs` yalnızca PDF’den canlı taslak üretimini dener.
- `tests/storage.cjs` Chrome ve WebKit’te dosya kopyalama hatasını tetikler. Yedeğin içeriğini ve eski sürümün kaydı değiştiremediğini doğrular.
- `PAYDA_FIXTURES` klasöründe `payda-test.png` ve `payda-test.pdf` varken `node tests/browser.cjs` ve `node tests/materials.cjs` çalıştır. OCR olmadan denemek için ayrı test sunucusunu geçersiz bir `TESSERACT_CMD` yoluyla başlat. `PAYDA_NO_OCR=1` ile `node tests/browser.cjs` çalıştırıp manuel metni, metin katmanlı PDF’yi ve tarama uyarısını kontrol et.
