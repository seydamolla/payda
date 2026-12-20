# PAYDA öğretmen ve model akışı · v1

Öğretmen PDF, kamera veya konu üzerinden dersi oluşturur. Ana sorular, alternatifler ve ipuçları onaylı derste saklanır. Öğrenci yanıtı normal akışta model beklemez. Ek destek gerektiğinde aynı sınıftaki eşdeğer istekler birleştirilir. Öğretmen paneli verileri üç saniyede bir yeniler.

## Derste kullanım

- **Eksik konuyu tekrar anlat** sınıfın hata dağılımı ve onaylı kaynakla açıklama hazırlar. Öğretmen açıklamayı sınıfa aktarmadan önce kontrol eder.
- **Pekiştirme testi oluştur** üç düzeyde birer soru hazırlar. Öğretmen önizlemeyi onaylayınca o anda katılmış oturumlara gönderilir. Test ana ders bitince açılır.
- **Kişisel ödev ver** gönderim anında yanlış yanıtı bulunan öğrencilere son hatalarıyla eşleşen bir soru atar. Aynı hataya sahip öğrenciler soruyu paylaşır. Tüm sınıfı kapsamak için etkinliğin bitmesini bekleyin.

Öğrenci aynı sekmede **Kodla katıl → Son görevlerimi aç** üzerinden geri dönebilir. Şık sırası oturum ve soru başına karıştırılır, yenilemede korunur. Ana etkinliğin sonuçları ile ek görevlerin sayıları ayrı izlenir.

## LLM geliştiricisine

Seviyeyi backend seçer. En az iki yanlış kolay başlangıç sağlar. Doğrudan ilerleyen, destek almayan ve son iki yanıtı doğru ve emin olan öğrenci zor düzeyde başlar. Diğerleri orta düzeyden başlar. Pekiştirmede doğru yanıtta bir üst, yanlışta bir alt düzey hedeflenir. İstenen düzey tüketildiyse elde kalan en yakın soru kullanılır.

Model girdisinde `beceri`, `kaynak`, `odak`, `seviye` ve `kacinilacak_sorular` alanlarını kullan. Kolayda tek adım, ortada başka bir bağlama uygulama, zorda çok adımlı çıkarım hedefle. Yalnız sayıları büyütmek zorluk ölçütü değildir. Çıktıda `prompt`, üç farklı `options`, sıfırdan başlayan `correct_index` ve cevabı vermeyen `hint` beklenir. Öğretmen gerçek zorluğu önizlemede kontrol eder.

## İşletim sınırları

Yerel model için tek backend süreci kullanın. Kuyruk çalışan iş dahil 32 farklı iş alır. Dolu kuyruk 429, bekleme süresi aşımı 504 döndürür. Pekiştirme havuzu üç soruyla sınırlıdır. Yeni set için öğretmen yeniden üretim ve onay yapar. Modelin doğrulanamayan çıktısı bir kez düzeltilmeye çalışılır.

Kamera OCR için Tesseract ve Türkçe dil verisi backend bilgisayarına kurulmalıdır. Standart dışı kurulumda `TESSERACT_CMD` yürütülebilir dosyayı, `TESSDATA_PREFIX` dil dosyalarının dizinini göstermelidir. Windows kullanıcı dizini olarak `%LOCALAPPDATA%\Tesseract-OCR\tessdata` da desteklenir.
