<div align="center">

# PAYDA

**Öğretmen denetiminde, öğrenci yanıtına göre şekillenen öğrenme atölyesi**

[Demo](#demo) · [Kurulum](#kurulum) · [Yapay zekâ](#model) · [Mimari](#mimari) · [API ve rapor](#api) · [Testler](#test) · [Belgeler](#belgeler)

</div>

**Aynı soruyu yanlış yapan iki öğrenciye aynı açıklama mı verilmeli?**

Kenarları 18 ve 7 cm olan bir dikdörtgenin çevresini soralım. Bir öğrenci **25 cm**, diğeri **43 cm** diyor. İlki yalnızca iki farklı kenarı toplamış, ikincisi bir kısa kenarı atlamış olabilir. Tek bir yanıtla bunu kesin olarak bilemeyiz. Öğretmenin bir sonraki adımda ne soracağı önemlidir.

PAYDA, öğretmenin ders kaynağından bir etkinlik hazırlamasını, öğrencinin yanıtına ve güven düzeyine göre farklı bir destek almasını ve ardından öğrendiğini **yeni bir soruda** denemesini sağlar. Öğretmen, sınıf raporunda hangi seçeneklerin öne çıktığını ve destekten sonra kaç oturumun doğru yanıtla sonlandığını görür.

| Öğretmen | Öğrenci | Sınıf raporu |
| --- | --- | --- |
| Kaynağı ve hedefi belirler, üretilen taslağı inceler ve yayımlar. | Kodla katılır, yanıtını ve ne kadar emin olduğunu bildirir. | Başlayan ve biten oturumları ayrı gösterir. |
| Soru, şık, açıklama ve ipuçlarını kontrol eder. | Gerektiğinde sade soru, takip sorusu veya destek alır. | Aşama bazında yanlış seçimleri ve son sorunun sonucunu gösterir. |

> [!IMPORTANT]
> PAYDA yerel kullanıma yönelik bir eğitim prototipidir. Öğretmen rolü doğrulanmış bir hesap sağlamaz. Sunucuyu internete açmayın ve demoda gerçek öğrenci bilgisi kullanmayın. Destek yolları öğretmene ipucu verir. Öğrenme güçlüğü tanısı koymaz.

<a id="demo"></a>
## Üç oturumda PAYDA demosu

[Kurulumdan](#kurulum) sonra [Öğrenme Atölyesi’ni açın](http://127.0.0.1:8231/atolye/). İlk denemede kısa, metin tabanlı bir kaynak kullanın. Böylece kamera ve OCR kurulumu gerekmez.

1. **Etkinliği hazırlayın.** Öğretmen ekranında ders kaynağını ve öğrenme hedefini girin. **Yapay zekâ ile hazırla** seçeneğini kullanın. Yeni soru üretimi için [API anahtarları](#model) gereklidir.
2. **Taslağı inceleyin.** Cevap anahtarını kendiniz çözerek kontrol edin. İlk ve sade sorunun aynı matematiksel işlemi gerektirdiğinden, son sorunun aynı kazanımı yeni bir durumda ölçtüğünden emin olun. Aşağıdaki prova için sade sorusu olan bir taslak seçin.
3. **Yayımlayın.** Öğretmen sekmesini açık tutun. Öğrencilerle yalnızca sınıf kodunu paylaşın. Yönetim anahtarı rapor ve silme işlemleri için öğretmen sekmesinde kalır.
4. **Üç ayrı öğrenci oturumu açın.** Her oturumda **Kodla katıl** seçeneğini kullanın. Aşağıdaki yanıtları şık metnine göre seçin. Seçeneklerin sırası değişebilir.
5. **Raporu karşılaştırın.** Üçüncü oturumu son sorudan önce durdurup raporu yenileyin. Ardından son yanıtı gönderin ve raporu tekrar açın.

| Oturum | İlk soru | Sade soru | Takip sorusu | Beklenen destek | Son soru |
| --- | --- | --- | --- | --- | --- |
| A | Yanlış | Doğru | Atlanır | Okuma | Doğru |
| B | Yanlış | Yanlış | Doğru | Yöntem | Doğru |
| C | Yanlış | Yanlış | Yanlış | Temel bilgi | Yanlış |

**Beklenen rapor** önce 3 başlayan ve 2 tamamlanan, sonunda 3 başlayan ve 3 tamamlanan oturum gösterir. Her destek yolunda bir oturum bulunur. Son soruyu doğru yanıtlayan oturum sayısı **2** olur. Raporu yenilemek sayıları değiştirmez.

Öğretmen sonuçları inceleyip [pekiştirme veya kişisel görev](docs/ogretmen-havuzu.md) hazırlayabilir. Prova bitince sınıfı silin. Sınıfsız deneme için **Bireysel çalışma** seçeneğini kullanın.

<a id="kurulum"></a>
## Kurulum

**Önerilen ortam** Windows, PowerShell, Git, Python 3.12, Node.js 22.13+ veya 24 ve npm. İlk kurulum paketleri internetten indirir. Özel depoyu klonlamak için GitHub erişimi gerekir.

```powershell
git clone https://github.com/seydamolla/payda.git
Set-Location payda
python --version
node --version
npm.cmd --version
# Önce aşağıdaki Groq ve Gemini anahtarlarını tanımlayın.
.\start.ps1
```

Depo zaten bilgisayarınızdaysa [sunucu anahtarlarını](#model) tanımlayıp kök dizinde `.\start.ps1` çalıştırın. [Başlatma betiği](start.ps1) Python sanal ortamını hazırlar, bağımlılıkları kurar, web arayüzünü derler ve FastAPI sunucusunu başlatır. Durdurmak için terminalde **Ctrl+C** kullanın.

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

## Web arayüzü

- [Öğrenci ana sayfası](http://127.0.0.1:8231/) dersleri ve sınıf filtrelerini `/api/v1/learn/topics` üzerinden alır. Konu seçimi, öğrenme hedefini atölyeye taşır. Kendi konunuzu da girebilirsiniz.
- [Öğretmen alanı](http://127.0.0.1:8231/?alan=ogretmen) kaynaklar, taslaklar ve materyaller içindir. **Etkinlik hazırla** ile sınıf çalışması oluşturulur.
- 1–12. sınıf seçenekleri örnek etkinlikler sunar. Konu kataloğu tam bir müfredat değildir. Alan seçimi hesap doğrulaması sağlamaz.
- Sistem Tesseract kurulumuna alternatif olarak Windows sanal ortamında `.venv/Tesseract-OCR/tesseract.exe` ve `.venv/Tesseract-OCR/tessdata/tur.traineddata` kullanılabilir.

Yerel üretim sunucusu açıkken, Playwright ve Chrome kurulu bir test ortamında `node tests/student.cjs` ile ana sayfa geçişlerini kontrol edebilirsiniz. Farklı bir port için `PAYDA_BASE_URL` ayarlayın.

<a id="model"></a>
## Groq ve Gemini ile üretim

Sunucuyu başlatmadan önce aynı PowerShell oturumunda anahtarları ayarlayın.
Anahtarları tarayıcıya, mobil uygulamaya veya repoya eklemeyin.

    $env:GROQ_API_KEY = [Net.NetworkCredential]::new("", (Read-Host "Groq" -AsSecureString)).Password
    $env:GEMINI_API_KEY = [Net.NetworkCredential]::new("", (Read-Host "Gemini" -AsSecureString)).Password
    # İsteğe bağlı ücretsiz yedek
    $env:OPENROUTER_API_KEY = [Net.NetworkCredential]::new("", (Read-Host "OpenRouter (isteğe bağlı)" -AsSecureString)).Password
    .\start.ps1

Groq analiz, çözüm ve soru denetimini yapar. Gemini içerik üretir. Geçici üretim hatalarında Groq devralır. Uzun kaynaklardan ilgili bölümler model gerektirmeyen sözcük sıralamasıyla seçilir. Sunucuda GROQ_MODEL ve GEMINI_MODEL değiştirilebilir.

İsteğe bağlı ücretsiz yedeği açmak için başlatmadan önce OPENROUTER_API_KEY tanımlayın. Groq kota veya bağlantı hatasında istek OpenRouter üzerinden uygun bir ücretsiz modele gönderilebilir. Yalnızca openrouter/free kullanılır. Sağlayıcı ve kapasite değişebilir. Veri toplama izni isteyen sağlayıcılar dışlanır. Bu anahtarı tanımlamazsanız OpenRouter kullanılmaz.

PDF ve görseller cihazda okunur. Fotoğraf ve taranmış PDF için Türkçe Tesseract gerekir. Çıkarılan metin ve soru içerikleri üretim sırasında dış hizmetlere gönderilir. Dosyalarda ve serbest metinlerde kişisel bilgi kullanmayın. Ağ erişimi, kota ve ücretleri kontrol edin. Otomatik denetimden sonra soruları öğretmen de incelemelidir.

<a id="mimari"></a>
## Sistem nasıl çalışıyor?

```mermaid
flowchart TD
    A["Metin, PDF veya fotoğraf"] --> B["Metin çıkarma ve gerekirse OCR"]
    B --> C["İlgili kaynak parçalarını seçme"]
    C --> D["Gemini ile taslak ve Groq ile denetim"]
    E["Ders, konu ve öğrenme hedefi"] --> D
    D --> F["Kalite kontrolleri ve öğretmen incelemesi"]
    F --> G["Yayımlanan etkinlik ve sınıf kodu"]
    G --> H["İlk yanıt ve güven düzeyi"]
    H --> I["Gerektiğinde sade soru veya takip sorusu"]
    I --> J["Uygun destek ve son soru"]
    H --> K["Doğru ve emin olduğunda doğrudan son soru"]
    J --> L["SQLite oturum verileri ve öğretmen raporu"]
    K --> L
```

**Model içerik üretir.** Öğretmen yayımlama kararını verir. **Uygulama destek yolunu belirler.** Bu karar için öğrencinin yanıtını ve güven düzeyini kullanan [akış kuralları](backend/learning.py) çalışır. Her şık seçiminde yeni bir model yanıtı beklenmez.

| Aşama | Karar |
| --- | --- |
| `initial` · İlk soru | Doğru ve emin yanıt doğrudan son soruya gider. Doğru ama emin olmayan yanıt takip sorusuna gider. Yanlış yanıtta varsa sade soru, yoksa takip sorusu açılır. |
| `plain` · Sade soru | Doğru yanıtta okuma desteği verilir. Yanlış yanıtta takip sorusuna geçilir. |
| `probe` · Takip sorusu | Doğru yanıtta yöntem desteği, yanlış yanıtta temel bilgi desteği verilir. |
| `transfer` · Son soru | Öğrenci yeni soruyu yanıtladığında oturum tamamlanır. |

### Web ve mobil bileşenler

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
## Sınıf API’si ve rapor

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

İlk ve son doğru sayıları arasındaki fark tek başına kalıcı öğrenmeyi kanıtlamaz. Yorumlarken soruların güçlüğünü ve tamamlamayan oturumları da dikkate alın. [Rapor alanlarının ayrıntıları](docs/classroom-rapor.md)

### Veri yaşam döngüsü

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
| Web açılıyor ama üretim başlamıyor | `Groq ve Gemini` anahtarlarını, kota ve ağ durumunu kontrol edin. Web sağlık kontrolü tek başına modelin çalıştığını göstermez. |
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
