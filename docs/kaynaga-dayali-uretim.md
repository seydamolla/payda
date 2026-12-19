# PAYDA canlı üretim ve tekrar kontrolü

## Öğretmen akışı

Atölyede öğretmen kaynak ve hedef girerek taslak oluşturur. Sınıfa katılım, öğretmenin onayladığı etkinliği kullanır. Öğrencilerin aynı soruları görmesi sınıf raporunun karşılaştırılabilirliğini korur. Seçeneklerin sırası karışır. Destek yolu cevaplara göre belirlenir. Seçenek için öğretmenin onayladığı bir öğrenci ipucu varsa o da gösterilir. Öğretmen notu öğrenciye gönderilmez. Etiket, yanlışın olası nedenini tarif eder. Tanı veya kesin öğrenme ölçümü sağlamaz.

Hazır yüzde etkinliği ve su döngüsü metni açıkça seçilen örneklerdir. Geriye uyumluluk için gövdesiz `POST /api/v1/learn/solo` örnek etkinliği açar. Canlı istemci `source` ve `goal` göndermelidir. Hatalı canlı üretimde hazır ders yüklenmez. Elle yapıştırılan metin örnekle aynı olsa bile manuel taslak açılır.

## Yerel modeller

Web, mobil API ve atölye aynı model seçme işlevini kullanır. Yerel modeller arasında önce `qwen3:4b-instruct`, ardından `llama3.2:latest` aranır. `PAYDA_MODEL` ile açık seçim yapılabilir. Kodlama ve embedding modelleri otomatik metin üretimine seçilmez. Atölyede `PAYDA_EMBED_MODEL` varsayılanı `qwen3-embedding:0.6b`. Model kurulu değilse veya sıralama başarısızsa tam kaynak korunur. Hiçbir model otomatik indirilmez.

Kaynak metnin alıntıyla eşleşmesi, cevabın doğruluğunu ispatlamaz. Sayısal kontroller ve bağımsız cevap kontrolü uygulanır. Aynı yerel modelin ikinci çağrısı da hata yapabilir. Öğretmen soru, açıklama ve ipuçlarını gözden geçirmelidir. Bağlam ön kontrolü tahminidir. Gerçek giriş miktarı için `prompt_eval_count` ve `num_ctx` kayıtlarını karşılaştırın.

## Tekrar ölçümü

Atölye aynı süreçte son 32 kabul edilmiş soru setinin metin özetlerini tutar. Sırası değişmiş aynı üçlü de tekrar sayılır. Yeniden başlatma geçmişi temizler. Anlamca eşdeğer bütün ifadeleri yakalama garantisi yoktur.

- `python -m pytest -q tests/test_grounded_generation.py` model olmadan kaynak değişimi, boş kaynak, etiketli destek, bağlam ve tekrarı dener.
- `python -m tests.ollama_grounding_probe` yerel modelde beş rastgelelik başlangıcı, değiştirilmiş bir olgu ve kaynaksız istek dener. Normal üretim sabit başlangıç kullanmaz. Bu kısa deney atölye dışındaki ham modeli ölçer. Boş kaynakta çıktının tüm alanları boş değilse test başarısız döner.
- `python -m pytest -q tests backend/tests` ortak test paketini çalıştırır. `tests/workshop.cjs` için `PAYDA_LIVE=extended` seçeneği, kaynakta hazır soru veya şık vermeden yerel atölyeyi sınar.

Bu makinedeki kısa Qwen denemesinde değişen yer adı izlendi. Beş soruda üç farklı ifade görüldü. İkili karakter dizisi benzerliğinin ortalaması 0,681 çıktı. Model boş kaynakta tamamen susmadı. Uygulama bu nedenle boş canlı istekleri model çağrısından önce reddeder. Bu ölçüm tek bir kurmaca örnekle sınırlıdır.
