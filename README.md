# PAYDA Öğretmen Alanı

Bu modül ders kaynaklarını yerel olarak metne çevirir. Öğretmen fotoğraf çekebilir, dosya seçebilir veya metin yazabilir. **Örnek metinle dene** ile dosya yüklemeden başlayabilirsiniz. **Metni çıkar** düğmesi sayfaları, paragrafları ve olası kişisel bilgileri gösterir. İncelemeden sonra metni kopyalayabilir veya sayfaları JSON olarak indirebilirsiniz.

## Kaynak hazırlama ve yerel kayıt

| Alan | Uygulanan özellikler |
| --- | --- |
| Öğretmen ekranları (3) | Farklı ekranlara uyumlu web uygulaması, mobil öğretmen görünümü, dosya yükleme ve kamera |
| Belge işleme (9) | Fotoğraftan Türkçe OCR, metin ve tarama içeren PDF'leri okuma, kırpma ve döndürme, biçim kontrolü, boyut ve sayfa sınırları, metin temizleme, sayfa ve paragraf ayrımı, olası kişisel verileri işaretleme, okunamayan belgelerde hata yönetimi |
| Yerel kayıt (4) | IndexedDB, ağ ve yerel servis durumlarının ayrı izlenmesi, otomatik taslak kaydı, bağlantı kesildiğinde kaydedilmiş taslakları geri açma |

Next.js arayüzü ve FastAPI belge servisi aynı yerel adreste çalışır. Bu sürümde merkezi hesap, ekip sunucusuna eşitleme veya yapay zekâ ile materyal üretimi yoktur.

## Materyal hazırlama

Örnek ders için **Materyallerim → Suyun yolculuğu → Kaydet ve karşılaştır** yolunu izleyin. Örnek etkinlik kütüphane boşken görünür. Ana sayfadaki **Örnek metinle dene** seçeneğinden de aynı içeriği açabilirsiniz. Örnek sorular hazırdır, uygulama kendiliğinden model çalıştırmaz.

1. Kaynak yükleyin ve **Metni çıkar** seçeneğini kullanın. Kişisel bilgi uyarısı çıkarsa metni kontrol edin. Gizlemeyi seçtiğinizde materyal kopyasında ve bu kopyadan indirilen istekte işaretli bilgiler gizli kalır. Kaynak taslağı değişmez.
2. **Materyal hazırla** ile ders, sınıf (1–12), konu, öğrenme hedefi, etkinlik dili, süre (5–180 dakika) ve soru hedefini (1–40) girin. Kısa cümleler, geniş satır aralığı, adım adım yönergeler, ipuçları, kavram sözlüğü ve ikinci dil seçeneklerini belirleyin.
3. **Kaydet ve karşılaştır** ile kaynağın bir kopyasını yerel kütüphaneye ekleyin. Soru ekleyebilir veya bir üretim sonucunu içe aktarabilirsiniz. Aynı kaynak tekrar kaydedilirse ayrı bir materyal oluşur.
4. **AI isteğini indir** kaynak paragraflarını ve tercihleri GenerationRequest biçiminde kaydeder. Konu alanı yerel kütüphanede kalır. **AI çıktısı yükle** bir GenerationOutput JSON dosyasını veya yapıştırılan metni alır. Kaynak ve paragraf kimlikleri eşleşen bölümler işaretlenir. Bu eşleştirme yanıtların doğruluğunu ölçmez. Yeni içe aktarım, onayınızla var olan soru düzenlemelerinin yerini alır.
5. Standart ve destekli sürümleri karşılaştırın. Soru, seçenek, öğretmen yanıtı ve yönerge düzenlenebilir. **İlk çıktıyı gör** ile orijinal sorulara bakabilirsiniz. **Onayı incele** her sürümü kapsar. Açık engelleyici bulgu varsa yeni, düzeltilmiş çıktı gerekir. Onay bu tarayıcıya aittir. Düzenleme ve yeni içe aktarım onayı kaldırır.
6. **Tahta modu** onaylı sürümün yönergelerini, soru ve seçeneklerini gösterir. Ayrı öğretmen yanıtı alanı tahtaya aktarılmaz. Soru metinlerini paylaşmadan önce gözden geçirin. Ok tuşları veya düğmelerle gezebilirsiniz.
7. **Materyallerim** bölümünde başlık, ders, hedef, sınıf ve konuyla arama yapabilir, onay durumuna göre süzebilir ve kayıtları açıp silebilirsiniz. Materyaller, kaynak taslaklarından ayrı bir IndexedDB veritabanında tutulur. Birini silmek diğerini etkilemez. Cihazlar arası aktarım yoktur.

### Kaynak PDF'yi görüntüleme

PDF seçtikten sonra **PDF önizleme** ile OCR beklemeden belgeyi görüntüleyin. PDF.js ve işçisi yerel paketten çalışır. Sayfa değiştirilebilir, %50–300 yakınlaştırılabilir ve PDF tahta görünümünde açılabilir. Kaynak PDF doğrudan gösterilir. Belgenin kendi içinde yer alan cevaplar veya kişisel bilgiler gizlenmez. Sınıfta açmadan önce belgeyi kontrol edin.

## Windows'ta çalıştırma

Python 3.13, Node.js 24 ve Tesseract 5 ile denendi. Fotoğraf ve tarama için Tesseract'ın Türkçe dil dosyası **tur.traineddata** gerekir. İngilizce paketi kuruluysa o da kullanılır. Aşağıdaki PowerShell komutlarını depo kökünde çalıştırın.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Set-Location frontend
npm.cmd ci
npm.cmd run check
npm.cmd run build
Set-Location ..
~~~

Tesseract otomatik bulunmazsa çalıştırılabilir dosya ve dil klasörü yollarını kendi kurulumunuza göre ayarlayın.

~~~powershell
$env:TESSERACT_CMD = 'C:\Program Files\Tesseract-OCR\tesseract.exe'
$env:TESSDATA_PREFIX = 'C:\Program Files\Tesseract-OCR\tessdata'
& $env:TESSERACT_CMD --list-langs
~~~

Arayüz derlendikten sonra sunucuyu başlatın.

~~~powershell
.\.venv\Scripts\python.exe -m uvicorn backend.demo:app --host 127.0.0.1 --port 8231
~~~

[Öğretmen alanını açın](http://127.0.0.1:8231/). Sunucuyu durdurmak için terminalde Ctrl+C kullanın. Masaüstü adresi yalnızca bu bilgisayardan açılır.

## Android ve iPhone

1. Telefonla bilgisayarı aynı güvenilir özel Wi-Fi ağına bağlayın. Bilgisayarda **Telefonda aç** düğmesine basın.
2. **QR kodu oluştur** ile 30 dakikalık bir bağlantı başlatın. QR kodunu telefonun kamerasıyla tarayıp Chrome veya Safari'de açın. Kodu başkalarıyla paylaşmayın.
3. **Kamera → Telefon kamerası** ile fotoğraf çekin ya da **Fotoğraf seç** ile galeriyi açın. Görseli döndürüp kırpabilirsiniz. **Metni çıkar** seçildiğinde dosya bağlı bilgisayara gider. PDF ve metin girişi de aynı ekrandadır.
4. İşiniz bitince bilgisayardaki telefon menüsünden **Bağlantıyı kapat** seçeneğini kullanın. QR penceresini kapatmak bağlantıyı sonlandırmaz. Taslaklar her cihazda kendi tarayıcısında saklanır.

**Bağlantı güvenliği.** Varsayılan Wi-Fi erişimi HTTP kullanır. QR oturum anahtarı şifreleme sağlamaz. Yalnızca kişisel bilgi içermeyen deneme belgeleri kullanın. Öğrenci bilgileri için yerel masaüstü sürümünü kullanın. Telefonda HTTPS kullanmak için sunucuyu başlatmadan önce PAYDA_TLS_CERT ve PAYDA_TLS_KEY ortam değişkenlerini, telefonun güvendiği ve bilgisayarın özel IP adresi için geçerli sertifika ile anahtarın yerel yollarına ayarlayın. Anahtarı depoya eklemeyin. Sertifika uyarılarını atlamayın.

Uygulama telefona erişimi kendiliğinden açmaz. Paylaşım sırasında yalnızca bilgisayarın seçilen özel IPv4 adresinde TCP 8232 dinlenir. Birden çok ağ bağdaştırıcısı varsa PAYDA_LAN_IP ile doğru özel IPv4 adresi seçilebilir. Güvenlik duvarı veya kablosuz ağın cihazları birbirinden yalıtması erişimi engelleyebilir. Uygulama güvenlik duvarını değiştirmez.

Canlı kamera önizlemesi ve kamera değiştirme güvenli tarayıcı bağlamı ve izin gerektirir. Telefonun kendi kamerası ile galeri seçenekleri cihazın dosya seçicisine bağlıdır. Tarayıcının açabildiği HEIC ve HEIF fotoğrafları JPEG'e dönüştürülür. Büyük kamera kareleri düzenlemeden önce küçültülür. Şifresiz bağlantıda otomatik panoya kopyalama yerine metin seçilebilir. HTTP ile telefonda sayfayı yeniden açabilmek için bilgisayar bağlantısı gerekir.

## Veriler ve sınırlar

- PDF, JPG, JPEG, PNG, WebP ve TXT desteklenir. Bir seferde tek dosya, en fazla 10 MiB, 5 sayfa, fotoğraf başına 25 megapiksel ve toplam 500.000 karakter kabul edilir. TXT için UTF-8 veya BOM içeren UTF-16 kullanın.
- PDF'de okunabilen metin katmanı önceliklidir. Metinsiz sayfalar OCR ile okunur. Aynı sayfada ayrı bir fotoğrafın içindeki yazılar atlanabilir. OCR sonuçlarını kaynakla karşılaştırın.
- Önizleme, e-posta, telefon, IBAN, kimlik numarası ve etiketli ad veya adres gibi örüntüleri arar. Tüm kişisel verileri bulamayabilir. Gizleme seçeneği önizlemeye, kopyaya ve JSON'a uygulanır. Orijinal taslak ve kaynak dosyası tarayıcıda maskelenmeden saklanır. Ortak cihazlarda işiniz bitince taslağı silin.
- İlk açılışta arayüz dosyaları önbelleğe alınır. Tarayıcının ağ göstergesi dış internete erişimi garanti etmez. Yerel servis ayrıca sorgulanır. Servis kapalıyken kaydedilen taslaklar aynı tarayıcı ve adreste açılabilir. Yeni metin çıkarma için servis çalışmalıdır.
- Sekmeyi kapatmadan önce **Taslak kaydedildi** durumunu bekleyin. Site verilerini temizlemek, gizli oturumu kapatmak veya tarayıcı depolamasının silinmesi taslakları kaybettirebilir. Önemli sonuçların kopyasını dışa aktarın.

## API

- GET /api/health servis ve OCR durumunu ayrı alanlarda döndürür.
- POST /api/documents/extract formda yalnızca bir file veya text alanı alır. Yanıt method, pages ve warnings alanlarını içerir. İşaretleme aralıkları sayfa metninde UTF-16 birimleriyle ölçülür. Sayfalar 1'den, aralıklar 0'dan başlar. Bitiş konumu aralığa dahil değildir.
- Ekip API'sine bağlamak için backend.documents.upload_router içindeki router kullanılabilir. Masaüstü uygulaması kullanıcı hesabı gerektirmez. Telefon servisi ayrı bir oturum anahtarıyla belge ve sağlık API'lerine erişim sağlar.

## Testler

Aynı Tesseract ayarlarıyla depo kökünde çalıştırın. Türkçe paket bulunmazsa gerçek OCR testi atlanır. Üretilen QR kodun görüntüden okunup erişim sağladığını sınayan isteğe bağlı test için sanal ortama zxing-cpp paketini kurun.

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
~~~

Tarayıcı testi için yerel sunucu açık, Chrome ve Türkçe OCR kurulu olmalıdır. İkinci bir PowerShell penceresinde depo kökünden çalıştırın.

~~~powershell
.\.venv\Scripts\python.exe -m tests.test_documents
npm.cmd install --prefix test-results --no-save --no-package-lock playwright@1.66.1
$env:NODE_PATH = (Resolve-Path test-results\node_modules).Path
$env:PAYDA_FIXTURES = (Resolve-Path test-results).Path
node tests\browser.cjs
~~~

Test, geçici Chrome profili ve sanal kamera kullanır. Metin girişi, maskeleme, JSON indirme, çevrimdışı yeniden açma, yerel servis kesintisi, bozuk PDF, mobil görünüm, fotoğraf düzenleme, OCR ve taslak silme akışlarını denetler.


Android ve iPhone tarayıcı profilleri için yukarıdaki test ortamında ek olarak aşağıdaki komutları çalıştırın. Testler geçici sunucuları yalnızca 127.0.0.1 adresinde 18231 ve 18232 portlarında başlatır. Fiziksel kamera, QR tarayıcı ve yönlendirici erişimi gerçek cihazlarla ayrıca doğrulanmalıdır.

~~~powershell
.\test-results\node_modules\.bin\playwright.cmd install webkit
.\.venv\Scripts\python.exe -m tests.mobile
node tests\materials.cjs
~~~

Materyal testleri açık yerel sunucu üzerinde çalışır. Örnek PDF'yi açar, ders formunu ve JSON aktarımını doğrular, öğretmen yanıtının tahtada olmadığını kontrol eder ve çevrimdışı kayıtları geri yükler. Üretim isteği ve örnek çıktının kontrolünde kullanılan şema feat/ai-engine dalındaki backend/ai/schemas.py dosyasıdır.
