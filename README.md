# PAYDA

**Aynı yanlış cevap, farklı öğrenme ihtiyaçları.**

PAYDA, öğretmenin bir ders kaynağından etkinlik hazırladığı, öğrencinin yanıtına ve ne kadar emin olduğuna göre destek aldığı bir öğrenme atölyesidir. Öğrenci desteğin ardından aynı kazanımı yeni bir soruda dener. Öğretmen hangi yanlışların yaygın olduğunu ve hangi destekten sonra öğrencilerin yeni soruyu çözebildiğini görür.

[Örnek ders](#demo) · [Yapay zekâ](#model) · [Öğrenci akışı](#mimari) · [Öğretmen raporu](#rapor) · [MEB müfredatı](#meb) · [Kurulum](#kurulum) · [Teknik belgeler](#belgeler)

<a id="demo"></a>
## Bir sınıfta üç farklı ihtiyaç

Öğretmen, **dikdörtgenin çevresini hesaplama** kazanımını seçer. Büyük dil modeli (LLM) soruları, çeldiricileri ve destek metinlerini hazırlar. Öğretmen cevap anahtarını, olası yanılgıları ve ipuçlarını inceler. Sınıf kodu ancak öğretmen etkinliği onaylayıp yayımladığında oluşur.

> **İlk soru**
>
> Bir okulun bahçesinde uzun kenarı 18 metre, kısa kenarı 7 metre olan dikdörtgen bir koşu parkuru var. Parkurun çevresinde bir tam tur koşan öğrenci kaç metre yol alır?
>
> **Seçenekler** &nbsp; 25 m · 43 m · 50 m

Üç öğrenci de **25 m** seçsin. Bu cevap, öğrencinin iki komşu kenarı toplayıp durduğunu düşündürebilir. Öğretmen aynı seçimin arkasındaki farklı ihtiyaçları görmek için şu akışı kullanabilir.

| Öğrenci | Sade soruda ne oldu? | Takip sorusunda ne oldu? | Sunulan destek |
| --- | --- | --- | --- |
| A | Kısa ifadeyle doğru yanıtladı. | Gerekmedi. | **Okuma** · Verilenleri ve isteneni metinde ayırma |
| B | Yine yanlış yanıtladı. | Karşılıklı kenarların eşit olduğunu bildi. | **Yöntem** · Dört kenarı sırayla yazıp toplama |
| C | Yine yanlış yanıtladı. | Karşılıklı kenarları eşleştiremedi. | **Temel bilgi** · Dikdörtgenin kenar özelliklerini hatırlama |

**Yeni uygulama sorusu** olarak öğretmen, kenarları 12 ve 5 metre olan dikdörtgen bir bahçenin tamamına kaç metre çit gerektiğini sorabilir. Öğrenci bu kez aynı bilgiyi farklı sayılarla ve farklı bir bağlamda kullanır.

Bu tablo örnek bir ders senaryosudur. Tek yanıttan öğrenme güçlüğü tanısı çıkarılamaz. PAYDA, öğretmenin bir sonraki öğretim kararını destekleyecek işaretler sunar.

**Öğretmenin gözlemleyebileceği fark** · A ve B yeni soruda 34 metreyi bulur, C ise 17 metreyi seçerse öğretmen C ile karşılıklı kenarları yeniden çalışmayı düşünebilir. Üç öğrencinin ilk yanıtları aynı olsa da sonraki adımları farklıdır.

### Eğitimde fırsat eşitliği

Öğrenciler aynı kazanıma farklı yollardan ulaşabilir. Sade soru, matematiksel işlemi koruyarak okuma yükünü azaltmayı amaçlar. **Dinle** seçeneği, destekleyen tarayıcılarda soruyu seslendirir. Öğrenci ayrıca daha basit bir açıklama, ek ipucu veya benzer bir alıştırma isteyebilir.

<a id="model"></a>
## Yapay zekâ hangi görevleri üstleniyor?

| Aşama | PAYDA nasıl çalışır? |
| --- | --- |
| Kaynak seçimi | Öğretmen ders notu, PDF, fotoğraf veya konu ve öğrenme hedefi verir. Uzun metinlerde sistem, hedefle örtüşen sözcükleri ve sayıları kullanarak ilgili bölümleri seçer. |
| Soru üretimi | LLM ilk soruyu, sade sürümünü, ön bilgiyi yoklayan takip sorusunu ve yeni uygulama sorusunu hazırlar. Yanlış seçenekler için olası yanılgılar ve ipuçları önerir. |
| Soru ve cevap denetimi | Sunucu, tanıdığı işlemleri Python ile yeniden hesaplar. Groq üzerinden çalışan analiz modeli, bağımsız çözüm gereken soruları önerilen anahtarı görmeden çözer. Ayrı bir incelemede doğruluğu ve pedagojik uygunluğu değerlendirir. |
| Öğrenci yanıtı | Sunucu, seçilen şıkkı öğretmenin onayladığı anahtarla karşılaştırır. Yanıtın doğruluğu ve güven düzeyi bir sonraki aşamayı belirler. |
| Oturuma özgü öğrenme profili | Sistem doğru ve yanlış yanıtları, güven düzeyini, yanlış seçenek etiketlerini ve alınan desteği oturum içinde bir araya getirir. LLM, ilgili beceriye ve hata odağına göre destek içeriği üretir. |
| Hataya göre yeni soru | Öğretmen kişisel ödev istediğinde sistem son yanlışın etiketini, etiket yoksa ilgili soruyu esas alır. LLM her hata odağı için yeni bir soru önerir. Öğretmen taslağı inceleyip gönderir. |
| Genel öğretmen raporu | Sunucu sınıf istatistiklerini hesaplar. Öğretmen desteği için sunucu, toplu verileri Groq üzerinden çalışan analiz modeline ileterek sınıf özeti veya sonraki ders için öneriler üretebilir. |

### Yayımlamadan önce hangi kontroller yapılır?

- **Kaynak ve kazanım** — Soruların kaynakta dayanağı bulunması ve aynı öğrenme hedefine hizmet etmesi kontrol edilir.
- **Sayılar ve seçenekler** — Kesir, yüzde, ardışık zam ve indirim gibi tanınan işlemler Python ile hesaplanır. Aynı değeri taşıyan şıklar ve cevap anahtarı uyuşmazlıkları denetlenir.
- **Okunabilirlik** — Sade sorunun Türkçe Ateşman okunabilirlik puanının ilk sorudan en az 15 puan yüksek olması aranır. Kısa metinlerde bu ölçü değişken olabileceğinden öğretmen iki ifadeyi birlikte inceler.
- **İpucu ve son soru** — Destek metinlerinin son sorunun cevabını açığa çıkarıp çıkarmadığı kontrol edilir.
- **Öğretmen onayı** — Sistem hatalı alanı yeniden ürettirebilir veya öğretmenden ek inceleme isteyebilir. Öğretmen onayı sınıfta yayımlama için zorunludur.

<a id="mimari"></a>
## Öğrencinin izleyeceği yol nasıl belirlenir?

Öğrenci her soruda **Eminim**, **Kararsızım** veya **Tahmin ettim** seçeneklerinden birini işaretler. [Akış kuralları](backend/learning.py) önceden hazırlanmış içerikler arasından bir sonraki adımı seçer. Böylece her yanıt için yeni bir model çağrısı beklenmez.

```mermaid
flowchart TD
    A["İlk soru ve güven düzeyi"] -->|Doğru ve emin| S["Yeni uygulama sorusu"]
    A -->|Doğru ama kararsız veya tahmin| T["Takip sorusu"]
    A -->|Yanlış| B{"Sade soru var mı?"}
    B -->|Evet| C["Sade soru"]
    B -->|Hayır| T
    C -->|Doğru| O["Okuma desteği"]
    C -->|Yanlış| T
    T -->|Doğru| Y["Yöntem desteği"]
    T -->|Yanlış| F["Temel bilgi desteği"]
    O --> S
    Y --> S
    F --> S
    S --> R["Öğretmen raporu"]
```

<a id="rapor"></a>
## Öğretmen rapordan nasıl yararlanır?

Öğretmen canlı raporda başlayan ve tamamlanan oturumları, sık seçilen yanlış şıkları, yanıtından emin olduğu hâlde hata yapanları ve destek yollarını görür. İlk ve son soru sonuçları birlikte gösterilir.

Örneğin üç oturumdan ikisi tamamlandıysa raporda **3 başlayan, 2 tamamlayan** görünür. Son soruyu henüz yanıtlamayan öğrenci başarısız sayılmaz. İlk ve son sorudaki doğru yanıt sayıları arasındaki fark, kalıcı öğrenmeyi tek başına kanıtlamaz.

Öğretmen rapordan üç işlem başlatabilir.

- **Eksik konuyu tekrar anlat** ile yaygın yanılgıya yönelik yeni bir açıklama hazırlar.
- **Pekiştirme testi oluştur** ile aynı beceriyi farklı zorluk düzeylerinde sınar.
- **Kişisel ödev ver** ile yanlış yanıtı olan öğrencilere hata türlerine uygun sorular gönderir.

[Öğretmen görevleri](docs/ogretmen-havuzu.md) · [Rapor alanları](docs/classroom-rapor.md)

<a id="meb"></a>
## MEB müfredatı ve kazanım eşleştirme

**Mevcut sürümde** öğretmen konu kataloğundan seçim yapabilir, kendi öğrenme hedefini yazabilir veya ilgili kazanımı ders kaynağıyla birlikte girebilir. Katalog 1–12. sınıflar için örnekler içerir. Resmî müfredatla otomatik eşitleme henüz devrede değildir.

**Planlanan entegrasyonda** MEB’in resmî öğretim programı sayfalarındaki kazanımlar HTML ayrıştırma (HTML parsing) ile alınacak. Örneğin öğretmen “dikdörtgenin çevresi” yazdığında sistem önce sınıf ve ders bilgisini kullanacak, ardından ilgili kazanımları kaynak bağlantılarıyla gösterecek.

1. Zamanlanmış görev, resmî sayfaların değişip değişmediğini kontrol edecek.
2. Ayrıştırıcı, sayfadaki başlık ve tablolardan ders, sınıf, ünite, kazanım kodu ve açıklamayı çıkaracak. Her kayıt kaynak adresi ve program sürümüyle saklanacak.
3. Yeni, değişen ve kaldırılan kayıtlar önceki sürümle karşılaştırılacak. Eksik veya hatalı ayrıştırma durumunda son doğrulanmış sürüm korunacak.
4. Öğretmenin seçtiği kazanım ve ilgili kaynak parçaları, soru üretimi sırasında LLM’e bağlam olarak verilecek. Bu yaklaşım, bilgi getirme destekli üretim (RAG) olarak adlandırılır. Müfredat değiştiğinde bilgi tabanı güncellenecek ve aynı dil modeli kullanılabilecek.

<a id="kurulum"></a>
## Kurulum

> **Sunucu yapılandırması** · Yeni içerik üretimi ve model destekli analiz için internet bağlantısı ve sunucuda geçerli erişim bilgileri gerekir. [Başlatma betiği](start.ps1), depo kökünde varsa `.env` dosyasını otomatik yükler. Elle başlatıyorsanız ortam değişkenlerini önceden tanımlayın veya Uvicorn komutuna `--env-file .env` ekleyin. Erişim bilgilerini tarayıcıya, mobil uygulamaya veya Git deposuna koymayın. [Sunucunun okuduğu ayarlar](backend/ai/cloud_client.py)

**Önerilen ortam** Windows, PowerShell, Git, Python 3.12, Node.js 22.13+ veya 24 ve npm. İlk kurulum paketleri internetten indirir. Özel depoyu klonlamak için GitHub erişimi gerekir.

```powershell
git clone https://github.com/seydamolla/payda.git
Set-Location payda
python --version
node --version
npm.cmd --version
# Yeni içerik üretecekseniz önce sunucu yapılandırmasını tamamlayın.
.\start.ps1
```

Depo zaten bilgisayarınızdaysa sunucu ayarlarını kontrol edip kök dizinde `.\start.ps1` çalıştırın. [Başlatma betiği](start.ps1) Python sanal ortamını hazırlar, bağımlılıkları kurar, web arayüzünü derler ve FastAPI sunucusunu başlatır. Durdurmak için terminalde **Ctrl+C** kullanın.

| Yerel adres | Ne zaman kullanılır? |
| --- | --- |
| [Öğrenme atölyesi](http://127.0.0.1:8231/atolye/) | Sınıf açma, öğrenci katılımı, bireysel çalışma ve rapor |
| [Materyal editörü](http://127.0.0.1:8231/?alan=ogretmen) | Belge yükleme, materyal karşılaştırma, düzenleme ve çıktı |
| [API belgesi](http://127.0.0.1:8231/docs) | İstek ve yanıt şemalarını inceleme |
| [Sağlık kontrolü](http://127.0.0.1:8231/api/v1/health) | Web servisinin ve veritabanı bağlantısının kontrolü |

<details>
<summary>Windows’ta kurulumu adım adım çalıştırma</summary>

Bir adım hata verirse sonraki komuta geçmeden önce terminal çıktısını inceleyin.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm.cmd --prefix frontend ci --no-fund --no-audit
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8231 --no-access-log
```

</details>

### Sınıfta deneme

1. [Öğrenme Atölyesi](http://127.0.0.1:8231/atolye/) içinde **Etkinlik hazırla** seçeneğini açın. Kısa bir ders notu ve tek bir öğrenme hedefi girip **Yapay zekâ ile hazırla** seçeneğini kullanın.
2. Soruları çözün, yanılgı etiketlerini ve ipuçlarını inceleyin. Onaylayıp yayımlayın. Öğretmen sekmesini açık tutun ve yalnızca sınıf kodunu paylaşın.
3. Aynı bilgisayarda üç ayrı öğrenci sekmesi açın. [Örnek dersteki](#demo) yanıt yollarını deneyin. Şıkların sırası değişebildiği için seçenek metnine göre ilerleyin.
4. Raporu açıp destek dağılımını karşılaştırın. Prova bitince sınıfı silin.

### Web arayüzü

- [Öğrenci ana sayfası](http://127.0.0.1:8231/) dersleri ve sınıf filtrelerini `/api/v1/learn/topics` üzerinden alır. Konu seçimi, öğrenme hedefini atölyeye taşır. Kendi konunuzu da girebilirsiniz.
- [Öğretmen alanı](http://127.0.0.1:8231/?alan=ogretmen) kaynaklar, taslaklar ve materyaller içindir. **Etkinlik hazırla** ile sınıf çalışması oluşturulur.
- 1–12. sınıf seçenekleri örnek etkinlikler sunar. Konu kataloğu tam bir müfredat değildir. Alan seçimi hesap doğrulaması sağlamaz.
- Sistem Tesseract kurulumuna alternatif olarak Windows sanal ortamında `.venv/Tesseract-OCR/tesseract.exe` ve `.venv/Tesseract-OCR/tessdata/tur.traineddata` kullanılabilir.

Yerel üretim sunucusu açıkken, Playwright ve Chrome kurulu bir test ortamında `node tests/student.cjs` ile ana sayfa geçişlerini kontrol edebilirsiniz. Farklı bir port için `PAYDA_BASE_URL` ayarlayın.

## Teknik mimari

[Kaynak işleme](backend/ai/source_tools.py) uzun belgelerde sözcük sıklığını, ayırt ediciliği ve bölüm uzunluğunu dikkate alarak metin parçalarını sıralar. PDF metni PyMuPDF ile çıkarılır. Taranmış sayfalar ve fotoğraflar için Pillow ve Türkçe Tesseract kullanılır. [Atölye kuyruğu](backend/workshop_jobs.py) üretim işlerini arka planda yürütür. Pydantic, model yanıtlarını beklenen veri yapısına göre doğrular.

| Bileşen | Sorumluluk |
| --- | --- |
| [Next.js web uygulaması](frontend/) | Materyal editörü, kaynak inceleme ve çıktı ekranları |
| [Atölye arayüzü](frontend/public/atolye/app.js) | Öğretmen, öğrenci ve rapor ekranları için sade JavaScript |
| [FastAPI](backend/main.py) · [Öğrenme API’si](backend/learning.py) | Ortak web sunucusu, proje kuyruğu, SQLite kayıtları ve sınıf akışı |
| [Yapay zekâ](backend/ai/) · [Etkinlik üretimi](backend/tutor.py) | Model seçimi, kaynak işleme, yapılandırılmış taslak üretimi ve doğrulama |
| [Kalite](backend/quality/) · [Çıktı](backend/output/) | Materyal kontrolleri ve baskı hazırlığı |
| [Expo istemcisi](mobile/) | Ayrı mobil servisle çalışan uygulama |

**Materyal editöründe** “Suyun yolculuğu” örneği kaynak metnini ve ders ayarlarını doldurur. **AI ile üret** üzerinden kaynağı onaylayıp üretimi başlatın. Kaynak ve üretim sunucuda proje olarak saklanır. Sonucu inceleyip **Materyale uygula** ile taslağı güncelleyin. Mevcut JSON dosyalarını yüklemek ve indirmek model çalıştırmaz.

**Telefon bağlantısı** için web kamerası eşleştirmesi ile öğrenci sınıf kodu farklı amaçlara hizmet eder. `127.0.0.1` her cihazın kendi adresidir. Expo istemcisinin kullandığı `backend.api.main` ayrı veritabanına sahiptir. Web kayıtları mobil servise kendiliğinden aktarılmaz. İki servisi aynı portta başlatmayın.

<a id="api"></a>
## Sınıf işlemleri ve rapor alanları

<details>
<summary>Teknik ekip için istek yolları ve rapor alanları</summary>

Aşağıdaki yolların ortak öneki `/api/v1/learn`. İstek gövdeleri için [OpenAPI sözleşmesini](contracts/openapi.yaml) veya çalışan sunucuda [etkileşimli belgeyi](http://127.0.0.1:8231/docs) kullanın.

| Metot ve yol | İşlev |
| --- | --- |
| `GET /topics` · `POST /draft` | Konuları alır veya etkinlik taslağı üretir. |
| `POST /publish` | Sınıfı açar, katılım kodunu ve öğretmen anahtarını döndürür. |
| `POST /rooms/{code}/join` | Yeni bir öğrenci oturumu başlatır. |
| `POST /answer` | Yanıtı işler, sonraki adımı veya tamamlanma durumunu döndürür. |
| `GET /rooms/{code}` | Sınıf raporunu öğretmenin `X-Owner` anahtarıyla getirir. |
| `DELETE /rooms/{code}` | Öğretmen anahtarıyla sınıfı siler. |
| `POST /solo` · `DELETE /solo` | Bireysel çalışma başlatır veya siler. |

**Raporun sayım birimi oturumdur.** Aynı kişi iki kez katılırsa iki oturum oluşur. Sınıf kodunun başındaki ve sonundaki boşluklar temizlenir, harfler büyütülür. Yönetim anahtarı aynen gönderilir. Başka sınıfın anahtarıyla rapor isteği `403` döndürür.

| Alan | Nasıl okunur? |
| --- | --- |
| `started` / `completed` | Tüm katılımlar / son soruya yanıt verenler |
| `initial` / `transfer` | Tamamlanan oturumlarda ilk / son doğru sayısı |
| `routes` | Tamamlanan oturumların `reading`, `strategy`, `foundation` ve `direct` dağılımı. Eksik yol 0 kabul edilir. |
| `wrong_choices` | Devam edenler dahil ilk sorudaki etiketli yanlışlar |
| `wrong_choices_by_step` | Veri bulunan aşamalardaki etiketli yanlışlar. İlk soru burada da yer aldığından iki listeyi toplamayın. |
| `listened` / `confident_errors` | Tamamlananlar içinde en az bir kez dinleme bildirenler / ilk yanıtından emin olup yanlış yapanlar |

İlk ve son sorudaki doğru yanıt sayıları arasındaki fark tek başına kalıcı öğrenmeyi kanıtlamaz. Yorumlarken soruların güçlüğünü ve tamamlamayan oturumları da dikkate alın. [Rapor alanlarının ayrıntıları](docs/classroom-rapor.md)

</details>

## Gizlilik ve veri yaşam döngüsü

PAYDA sınıf içi kullanıma yönelik bir prototiptir. Öğretmen alanı seçimi kimlik doğrulaması sağlamaz. Sunucuyu herkese açık internete açmayın. PDF ve görseller yerel sunucuda okunur. İçerik üretimi ve analiz sırasında ilgili metinler, sorular veya toplu istatistikler dış hizmetlere iletilebilir. Demoda gerçek öğrenci bilgisi kullanmayın. Oturum verileri kalıcı bir öğrenci profiline dönüştürülmez.

- Sınıf oturumu tamamlanınca soru ve seçenek metinleri oturum kaydından çıkarılır. Rapor için puanlar, yol ve yanıt etiketleri gibi özetler kalır. Yayımlanan sınıfı ayrıca silin.
- Bireysel yanıtlar çalışma tamamlandığında veya **Çalışmayı bırak ve sil** seçildiğinde silinir. Yarım kalan bireysel çalışmalar son işlemden 24 saat sonra zaman aşımına uğrar. `PAYDA_SOLO_TTL_SECONDS` süreyi saniye olarak değiştirir.
- Temizlik sunucu başlarken, bireysel çalışma açılırken, yanıt alınırken ve dakikada bir çalışır. Zaman damgası olmayan eski kayıtlarda süre ilk geçişte başlar. Bu süre sınıf oturumlarına uygulanmaz.

<a id="test"></a>
## Testler ve sorun giderme

Kurulumdan sonra depo kökünde yeni bir PowerShell penceresi açın.

```powershell
# Sınıf API’si ve matematik akışı
.\.venv\Scripts\python.exe -m pytest -q tests/test_classroom_api.py tests/test_workshop_math.py

# Tüm Python testleri ve web kontrolleri
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run check

# Expo istemcisi
npm.cmd --prefix mobile ci
npm.cmd --prefix mobile run typecheck
npm.cmd --prefix mobile test
```

API şeması değiştiğinde `.\.venv\Scripts\python.exe -m backend.spec` ile sözleşmeyi yeniden üretin ve `git diff -- contracts/openapi.yaml` ile farkı inceleyin. Otomatik testlerden sonra yeni bir kaynakla [canlı provayı](#demo) tekrarlayın. Testlerin geçmesi, modelin her yeni soruyu doğru çözeceğini garanti etmez.

| Belirti | İlk kontrol |
| --- | --- |
| Web açılmıyor | Başlatma terminalinde derleme hatası olup olmadığına ve 8231 portuna bakın. Sağlık adresini açın. |
| Web açılıyor ama üretim başlamıyor | Sunucudaki erişim ayarlarını, kullanım kotasını ve ağ bağlantısını kontrol edin. Web sağlık kontrolü tek başına modelin çalıştığını göstermez. |
| Taslak doğrulamadan geçmiyor | Hata ayrıntısını okuyun. Kaynağı tek kazanıma daraltın, cevap anahtarını ve çeldiricileri inceleyin. |
| Taranmış PDF boş geliyor | Yerel OCR için `tesseract --list-langs` içinde `tur` arayın. Aynı içeriği düz metinle deneyerek OCR sorununu ayırın. |
| Rapor açılmıyor | Etkinliği yayımladığınız öğretmen sekmesini ve o sınıfa ait yönetim anahtarını kontrol edin. |
| Destek sayısı katılım sayısından düşük | Dört yolun toplamını `completed` ile karşılaştırın. Devam eden oturumlar henüz yol dağılımına girmez. |

<a id="belgeler"></a>
## Proje belgeleri

- **Demo ve öğretmen deneyimi** · [Atölye provası](docs/atolye-prova.md) · [Öğretmen havuzu](docs/ogretmen-havuzu.md) · [Rapor sözleşmesi](docs/classroom-rapor.md)
- **Geliştirme** · [Web ve belge okuma](docs/ceyhun.md) · [Kuyruk ve onay](docs/şeyda.md) · [Kalite ve baskı](docs/validation-output.md) · [Mobil](docs/mobil.md)
- **Ekip** · [İş bölümü ve prova](docs/ekip.md) · [Kaynak lisansları](docs/kaynak-lisanslari.md)

Ortak web demosunu çalıştırırken modül notlarındaki eski bağımsız başlatma komutları yerine kökteki [start.ps1](start.ps1) dosyasını kullanın.
