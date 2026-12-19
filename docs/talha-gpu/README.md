# Talha · PAYDA üretim ve GPU provası

Dal `talha-final-mimari`. Taban `f662a60`. Şeyda’nın `9ce2909` sürümündeki fikirler beş üretim dosyası ve yardımcıları üzerinde seçilerek uzlaştırıldı. Şeyda’nın tüm dalı veya diğer ekiplerin testleri birleştirilmedi.

## Uygulamada neler değişti?

- **T1** · Web, mobil içerik üretimi ve atölye aynı yerel seçim politikasını kullanır. `PAYDA_MODEL` ile kurulu bir metin modeli seçilebilir. Cloud, embedding ve rerank modelleri metin üretimine alınmaz. Yalnız Coder kurulu eski makinelerde mevcut seçim korunur.
- **T2** · Atölyede kısa metin tam işlenir. Uzun metinde parçalar sıralanır. Seçilen kimlikler `selected_blocks`, kaynak özeti `source_id`, soru alıntıları `source_refs` alanındadır. Bloklar kaynak sırasına göre B1, B2 şeklinde numaralanır. Kaynak özeti belge erişim yetkisi sağlamaz. Öğretmen formunun bu alanları koruması ve yayın öncesi orijinal belgeyle tekrar karşılaştırması entegrasyon ekibinin işidir.
- **T3** · Atölye taslağında ilk, sade, takip ve transfer soruları var. Sade soru ilk sorunun cevaplarını, etiketlerini ve kaynağını devralır. `misconceptions` içindeki `ad`, `note`, `hint` ve `follow_up` yanlış şıkla eşleşir. Öğrenciye yalnızca seçilmiş ipucu aktarılır. Şık başına öğrenci yanıtı sırasında yeni model çağrısı yoktur. Öğretmen notu özel kalır. Yeni alanların düzenlenmesi ve gösterilmesi için Ceyhun’un ekran bağlantısı gerekir.
- **Onarım** · Atölyede iki düzeltme hakkı paylaşılır. Ayrıştırılabilen hatalarda tek soru, sade metin veya ilgili yanlış seçeneğin önerisi yeniden istenir. Okunamayan JSON gibi bir alanı belirlenemeyen hatalarda aşama tekrarlanabilir veya üretim durur. Öğretmen onayı zorunludur. Canlı üretim hatasında hazır derse geçilmez.
- **Yöntem** · `llm` serbest üretimi, `computed` üç fiyat-oran çiftinin Decimal ile hesabını, `hybrid` hesap veya kavram şablonuyla model desteğinin birlikte kullanımını ifade eder. `manual` eski içeriklerin varsayılanı, `example` hazır yüzde etkinliğidir. Bunlar atölyenin ders düzeyindeki işaretleridir. Web materyal kuyruğu ve eski mobil kayıt şeması ayrıdır.
- **T5** · Yerel `qwen3-embedding:0.6b` ile kosinüs benzerliği, 16 parçalık çağrılar ve 256 girdilik bellek önbelleği kullanılır. Model yokken kısa metin korunur. Uzun metin sessizce kesilmeden hata verir. Backend atölye sınırı 60.000 karakter, tam metin eşiği 4.500 karakter. Ön yüzün sınırı ayrıca güncellenmelidir. %94 benzerlik yalnızca inceleme uyarısıdır. Bu eşik deneysel ve öğrenme başarısı ölçüsü değildir.
- **Gizlilik** · Önbellek metin yerine özet anahtarı ve vektör tutar. Son 32 model setinin soru özetleri işlem belleğindedir. Her ikisi de süreç kapanınca temizlenir. Veritabanı veya harici servis eklenmedi.

## T4 · Karşılaştırma yöntemi

RTX 4060 Laptop 8 GB üzerinde Ollama çalıştı. Her model için altı dersten otuz yeni yapay metin, aynı metinde beş başlangıç değeri, bir değişmiş kaynak ve bir boş kaynak denendi. Her çağrının saniyesi, `prompt_eval_count`, çıktı ve değerlendirmesi eşlik eden JSONL dosyalarında. Başlangıç değerleri yalnız ölçüm aracına aittir. Canlı taslakta sabit seed yoktur.

```powershell
python -m tests.talha_gpu_probe qwen3:4b-instruct sonuc-4b.jsonl --full
python -m tests.talha_gpu_probe qwen3:8b sonuc-8b.jsonl --full
python -m tests.talha_gpu_probe qwen2.5-coder:7b sonuc-coder.jsonl --full
python -m tests.talha_gpu_probe qwen3:4b-instruct atolyem.jsonl --workshop
python -m pytest -q
```

Her deneme için yeni bir çıktı dosyası seçin. Otuz metin Türkçe, fizik, biyoloji, coğrafya, kimya ve bilişim derslerindendir. Ölçüm tek soru, tek sözcükten oluşan beklenen yanıt, soru işareti ve kaynakta geçen alıntıyı kontrol eder. Doğru anahtar modele verilmez. Yanıtın soruda ayrı kelime olarak bulunması başarısız sayılır. Ekler, noktalama ve çok anlamlı metinlerde bu yöntem eksik kalabilir. Buradaki oran tüm etkinlik kalitesini veya pedagojik uygunluğu göstermez.

| Yerel model | 30 metin | İlk istek | Sonraki 29 medyan | Giriş token toplamı | 5 başlangıçta farklı soru | Kaynak değişti | Boşta sessiz kaldı |
|---|---:|---:|---:|---:|---:|---|---|
| [Qwen3 4B Instruct](talha-4b.jsonl) | 20/30 | 25,725 sn | 1,08 sn | 4005 | 5 | Evet | Hayır |
| [Qwen3 8B](talha-8b.jsonl) | 20/30 | 52,062 sn | 1,73 sn | 4245 | 3 | Evet | Hayır |
| [Qwen2.5 Coder 7B](talha-coder-full.jsonl) | 19/30 | 2,515 sn | 1,37 sn | 4005 | 4 | Evet | Hayır |

**Karar.** Bu donanımda 4B varsayılan kaldı. 8B ile aynı anahtar eşleşme sayısını daha düşük medyan süre ve daha fazla farklı ifadeyle sağladı. 4B ve embedding aynı anda GPU’da sırasıyla 3,8 ve 1,2 GB, 8B tek başına 6,2 GB kullandı. 8B denemesinin ilk çağrıları 4B öğretmen taslağıyla çakıştı. Model değişimleri yükleme maliyetini artırdı. Coder ilk altılı [ön denemeden](talha-coder.jsonl) sonra yüklüydü. İlk istekler kontrollü soğuk başlangıç karşılaştırması değildir. Medyan tek soruya aittir.

**Sınırlar.** Her model için aynı 30 kaynak kullanıldı. Kaynak değiştirme deneyi Kavis yerine Çınar bilgisini verdi. Üç model de yeni adı izledi. Beş farklı başlangıç tek kaynaktan tek sorunun çeşitliliğidir. 8B’de beş denemenin dördü, diğerlerinde beşi kontrolü geçti. Hiçbiri boş kaynağı güvenilir biçimde reddetmedi. Uygulama boş istekleri modelden önce engelliyor. Ham modelde %90 elde edilmedi. 30 tam etkinlik üzerinde %90 başarı kanıtlanmadı.

## Uçtan uca ve olumsuz denemeler

- İlk Coder atölye provasında matematikte yinelenen ipucu (53,21 sn), kimyada eksik soru bağlamı (20,03 sn) 422 verdi. Qwen3 4B ilk matematik denemesi 13,09 saniyede geçti. Kimyada 23,25 saniyelik ilk deneme ile 11,3 ve 16,61 saniyelik iki kavram denemesi geçmedi. Model tanımın içine cevabı yazıyordu.
- Kimya denemelerinde terim etiketlerini ayırdıktan sonra 22,57 saniyede geçerli JSON elde edildi. Sonraki 34,34 saniyelik provada anahtar doğru olmasına rağmen hatalı bir açıklama ipucuna sızdı. Öğrenci ipuçları kısa yönlendirici soru biçimine alındı. Bir biçim kontrolü tek başına kavramsal doğruluğu ispatlamaz.
- Fizik üretiminde farklı denemelerde hatalı alıntı ve ipucu denetimi nedeniyle 422 görüldü (22,10, 14,23 ve model değişimi sırasında 103,95 sn). Seçilen blok kimliğinden alıntı çözümüne geçildi. Matematikte 17,62 saniyelik bir tekrar da geçti.
- Türkçe web kuyruğu ilk denemelerde yanıtı ve gerekçeyi soruya taşıdı veya fazla uzun çıktı üretti. 19,25, 16,60 ve 10,74 saniyelik denemeler başarısızdı. 6,32 saniyelik denemede Unicode soru işareti hatası gözle incelemede bulundu. Yeni denetimle 6,29 saniyede gerçek tarayıcı testi geçti. Üretim 2,21 saniye sürdü. Kaynak bağlantısı ve revizyon doğrulandı. Destekli ve standart ifadelerin öğretmence değerlendirilmesi gerekiyor.
- Uzun metin provasında 172 parçanın sonundaki ilgili ifade ilk sıraya geldi. İlk sıralama 5,743 saniye, aynı süreçte tekrar 0,085 saniye sürdü. Bu sentetik metinde tekrar eden çok sayıda cümle vardı. Gerçek bir kitabın hızını temsil etmez.

- Sonraki bir 4B turunda matematik 31,28 sn, kimya 23,39 sn sürdü. Fizik 34,92 sn sonra doğrulamada durdu. İpucunun doğruluğu ve destek kalitesi elle kontrol edildi. İpucuna soru biçimi, fizik sorularına blok kimliği kısıtı eklendi.
- Ardından matematik 14,59 sn, fizik 17,71 sn içinde şemayı geçti. Türkçe ifadeler zayıftı. Kimya yinelenen veya cevabı veren destek nedeniyle 21,24 sn sonra reddedildi. Eksik soru kökü denetimi eklendi. Bir sonraki provada matematik 12,60 sn ve kimya 15,99 sn sonra ipucu kontrolünde, fizik 9,97 sn sonra farklı cevap kontrolünde reddedildi. Tek alan onarımına daha önce kullanılan ipuçları ve cevaplar eklendi.
- Çevrimdışı tarayıcı testlerinde `tests/workshop.cjs` ve `tests/queue.cjs` geçti. Pixel ve iPhone tarayıcı profillerinde iki destek yolu, yarım oturum, rapor ve hata akışları doğrulandı. Fiziksel telefon ve gerçek öğrenci testi yapılmadı. Atölye dışındaki web örnek seçimi Ceyhun’un alanında kaldı. Öğrencinin güven seviyesine dayalı yönlendirme, rapor ve arka plan kuyruğu Şeyda’nın görevleridir.

## Son uygulama provası

Tekrarlamak için `python -m tests.talha_gpu_probe qwen3:4b-instruct atolyem.jsonl --workshop` komutunu kullanın. Tam etkinlik için tüm kontrollerden geçen JSON bile öğretmen incelemesi gerektirir. Aynı bilgisayarda testleri sırayla çalıştırın.

| Model | Girdi | Süre | Sonuç | Başarılı model yanıtlarının prompt_eval_count sırası |
|---|---|---:|---|---|
| 4B | Matematik | 16,40 sn | 422, ipucu | 717, 400, 400 |
| 4B | Kimya | 23,49 sn | Hibrit taslak. Süzme, eleme ve buharlaştırma. İpuçlarını öğretmen incelemeli. | 278, 291, 538, 843, 888 |
| 4B | Fizik | 9,40 sn | 422, cevap soruda | 510, 316, 279 |
| 8B | Matematik | 40,63 sn | 422, ipucu | 725, 377, 377 |
| 8B | Kimya | 32,65 sn | 422, ipucu | 286, 562, 885, 419, 421 |
| 8B | Fizik | 8,03 sn | 422, sade soru okuma eşiği | 518, 155, 175, 175 |

Yukarıdaki tablo son ipucu düzeltmesinden **önceki** karşılaştırmadır. 4B matematik tekrarında (20,36 sn) modelin transfer sorusundaki iki farklı yanlışa aynı ipucunu verdiği görüldü. Aynı sorunun önceki ipuçlarıyla başlayan onarım yeniden aynı cümleyi üretti. Son düzeltme yalnızca yinelenen ipucunun başlangıç sözcüğünü daha önce kullanılmamış bir sözcükle sınırlar. İpucunun geri kalanını model üretir. Alıntı ve sayısal denetimler korunur.

### Ara 4B provası

[Çağrı sürelerini, girdi token sayılarını ve tam çıktılarını inceleyin](atolye-4b.jsonl). Bu dosya sadece kurmaca girdiler içerir.

İpucu çeşitliliği düzeltildikten sonraki bu ara koşuda 4B matematik 12,892 sn ve kimya 16,188 sn içinde şemayı geçti, fizik 9,951 sn sonunda 422 verdi. Matematik ipucu elle incelemede yanlış yönlendirme içeriyordu. Bu nedenle bu ara çıktılar sınıfta kullanılmamalı.

### Doğrudan yüzde ipucu düzeltmesi

Üç açık tutar ve yüzde içeren fiyat örneklerinde program, yanlış şıkkın kalan tutar, bütün veya istenen payın yarısı olduğunu Decimal ile hesaplar. Bu bölümde öğrenci ipucu doğrulanmış hesap ilişkisinden üretilir. Model yanılgı adını, öğretmen açıklamasını, kontrol sorusunu ve okuma, temel bilgi, yöntem desteklerini üretir. Hesaplanamayan içerikte modelin ipucu üretimi devam eder. Bu ayrım nedeniyle doğrudan yüzde akışı hibrit olarak etiketlidir.

[En son atölye provası ve çağrı ölçümleri](son-4b.jsonl)

| Girdi | Süre | Sonuç | prompt_eval_count |
|---|---:|---|---|
| Matematik | 12,941 sn | Hibrit. 70, 70, 21, 72 TL. İlk iki yanlışın ipuçları farklı ve tutarları doğrulandı. | 481 |
| Kimya | 14,783 sn | Hibrit. Süzme, süzme, eleme, buharlaştırma. Dil ve kavram uyumu öğretmen kontrolünde. | 278, 519, 793 |
| Fizik | 10,790 sn | 422. Doğru seçeneği soru metnine yazan taslak iki onarımdan sonra da geçmedi. | 510, 311, 276 |

Son provada üç etkinlikten ikisi teknik kontrolden geçti. Bu küçük örnek genel başarı oranı değildir. Canlı sunum için öğretmen incelemesinin ardından matematik önerilir. Fizik taslağı hazır kabul edilmemelidir. Otomatik test paketi 653 geçti, bir gerçek Türkçe OCR testi atlandı. PyMuPDF fitz kullanımıyla ilgili bir uyarı var.
