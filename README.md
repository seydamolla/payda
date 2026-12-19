# PAYDA Öğretmen Alanı

Bu modül ders kaynaklarını yerel olarak metne çevirir. Öğretmen fotoğraf çekebilir, dosya seçebilir veya metin yazabilir. **Örnek metinle dene** ile dosya yüklemeden başlayabilirsiniz. **Metni çıkar** düğmesi sayfaları, paragrafları ve olası kişisel bilgileri gösterir. İncelemeden sonra metni kopyalayabilir veya sayfaları JSON olarak indirebilirsiniz.

## Ceyhun'un bağımsız 16 görevi

| Alan | Uygulanan özellikler |
| --- | --- |
| Öğretmen ekranları (3) | Farklı ekranlara uyumlu web uygulaması, mobil öğretmen görünümü, dosya yükleme ve kamera |
| Belge işleme (9) | Fotoğraftan Türkçe OCR, metin ve tarama içeren PDF'leri okuma, kırpma ve döndürme, biçim kontrolü, boyut ve sayfa sınırları, metin temizleme, sayfa ve paragraf ayrımı, olası kişisel verileri işaretleme, okunamayan belgelerde hata yönetimi |
| Yerel kayıt (4) | IndexedDB, ağ ve yerel servis durumlarının ayrı izlenmesi, otomatik taslak kaydı, bağlantı kesildiğinde kaydedilmiş taslakları geri açma |

Next.js arayüzü ve FastAPI belge servisi aynı yerel adreste çalışır. Bu sürümde merkezi hesap, ekip sunucusuna eşitleme veya yapay zekâ ile materyal üretimi yoktur.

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

[Öğretmen alanını açın](http://127.0.0.1:8231/). Sunucuyu durdurmak için terminalde Ctrl+C kullanın. Bu adres yalnızca sunucunun çalıştığı bilgisayardan açılır. Kamera erişimi için tarayıcı izni ve güvenli bağlam (localhost veya HTTPS) gerekir.

## Veriler ve sınırlar

- PDF, JPG, JPEG, PNG, WebP ve TXT desteklenir. Bir seferde tek dosya, en fazla 10 MiB, 5 sayfa, fotoğraf başına 25 megapiksel ve toplam 500.000 karakter kabul edilir. TXT için UTF-8 veya BOM içeren UTF-16 kullanın.
- PDF'de okunabilen metin katmanı önceliklidir. Metinsiz sayfalar OCR ile okunur. Aynı sayfada ayrı bir fotoğrafın içindeki yazılar atlanabilir. OCR sonuçlarını kaynakla karşılaştırın.
- Önizleme, e-posta, telefon, IBAN, kimlik numarası ve etiketli ad veya adres gibi örüntüleri arar. Tüm kişisel verileri bulamayabilir. Gizleme seçeneği önizlemeye, kopyaya ve JSON'a uygulanır. Orijinal taslak ve kaynak dosyası tarayıcıda maskelenmeden saklanır. Ortak cihazlarda işiniz bitince taslağı silin.
- İlk açılışta arayüz dosyaları önbelleğe alınır. Tarayıcının ağ göstergesi dış internete erişimi garanti etmez. Yerel servis ayrıca sorgulanır. Servis kapalıyken kaydedilen taslaklar aynı tarayıcı ve adreste açılabilir. Yeni metin çıkarma için servis çalışmalıdır.
- Sekmeyi kapatmadan önce **Taslak kaydedildi** durumunu bekleyin. Site verilerini temizlemek, gizli oturumu kapatmak veya tarayıcı depolamasının silinmesi taslakları kaybettirebilir. Önemli sonuçların kopyasını dışa aktarın.

## API

- GET /api/health servis ve OCR durumunu ayrı alanlarda döndürür.
- POST /api/documents/extract formda yalnızca bir file veya text alanı alır. Yanıt method, pages ve warnings alanlarını içerir. İşaretleme aralıkları sayfa metninde UTF-16 birimleriyle ölçülür. Sayfalar 1'den, aralıklar 0'dan başlar. Bitiş konumu aralığa dahil değildir.
- Ekip API'sine bağlamak için backend.documents.upload_router içindeki router kullanılabilir. Yerel uygulama kimlik doğrulaması içermez.

## Testler

Aynı Tesseract ayarlarıyla depo kökünde çalıştırın. Türkçe paket bulunmazsa gerçek OCR testi atlanır.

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
