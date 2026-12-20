# PAYDA

Ders kaynağından öğretmen denetimli etkinliğe. Ortak web uygulaması için tek giriş noktası **backend.main:app**. Yerel demo verileri kullanın. V4 öğretmen uçları hesap doğrulamaz. Sunucuyu internete açmayın.

## Windows · hızlı başlangıç

Python 3.12 ve Node.js ile depo kökünde çalıştırın.

```powershell
.\start.ps1
```

Web adresi http://127.0.0.1:8231/ ve [API belgesi](http://127.0.0.1:8231/docs). İlk kurulum paketleri indirir. AI için Ollama üzerinde yerel bir metin modeli gerekir. Model durumu üretim başlarken kontrol edilir. Hazır atölye örneği model gerektirmez. Fotoğraf ve taranmış PDF için Tesseract ve tur.traineddata gerekir. Metin girişi ve metin katmanlı PDF bunlardan bağımsızdır.

### Yerel model kurulumu

```shell
ollama pull qwen3:8b
ollama pull bge-m3:latest
```

Web, atölye ve mobil servis metin üretiminde önce `qwen3:8b`, kaynak sıralama ve benzerlik kontrolünde önce `bge-m3:latest` kullanır. Bunlar yoksa kurulu `qwen3:4b-instruct` ve `qwen3-embedding:0.6b` tercih edilir. Uygulama kendiliğinden model indirmez. Sunucu `http://127.0.0.1:11434` adresinde çalışmalıdır.

Başka bir kurulu modeli seçmek için backend'i başlatmadan önce `PAYDA_MODEL` veya `PAYDA_EMBED_MODEL` ayarlayın. Boş `PAYDA_EMBED_MODEL` anlamsal aramayı kapatır. Uzun kaynakların seçimi için bir embedding modeli gerekir.

RTX 4060 8 GB için kısa isteklerde hedef 4096 token. Büyük isteklerde metni kesmemek için bağlam 8192'ye çıkabilir. Bu durumda Ollama modelleri sırayla yükleyebilir. Gecikmeyi azaltmak için kaynakları bölün veya tek seferde daha az soru isteyin.

## Öğrenme atölyesi

[Atölyeyi aç](http://127.0.0.1:8231/atolye/) · [Ekip görevleri ve prova planı](docs/ekip.md)

1. Öğretmen olarak hazır örneği seçin veya çalışan Ollama modeliyle kendi kaynağınızdan taslak üretin. Soruları, doğru yanıtları ve destek metinlerini kontrol edip yayımlayın. Öğretmen sekmesini açık tutun.
2. Üç ayrı oturumda öğrenci olarak kodla katılın. Her yanıtta **Eminim** seçin. Hazır yüzde örneğinde seçeneklerin sırası değişebilir.

Güncel örnekte sade soru ilk soruyla aynı tutarı ve oranları kullanır. Sade soru 60 TL ile başlıyorsa eski örnek açıktır. O sürümde ilk iki oturumda 60 TL, üçüncüde 45 TL seçin.

| Oturum | İlk soru | Sade soru | Ön bilgi kontrolü | Destek | Yeni örnek |
| --- | --- | --- | --- | --- | --- |
| 1 | 100 TL | 80 TL | 30 TL | Yöntem | 198 TL |
| 2 | 100 TL | 80 TL | 15 TL | Temel bilgi | 198 TL |
| 3 | 100 TL | 96 TL | Atlanır | Okuma | 198 TL |

3. Öğretmen raporunu yenileyin. Sayılar çalışma oturumlarını gösterir. Deneme bitince sınıfı silin. Bireysel çalışma için sınıf kodu gerekmez.

Bu bir yerel web demosudur. Roller kalıcı hesap oluşturmaz. Rapor erişimi için son sınıfın anahtarı öğretmen sekmesinde tutulur. Model soru ve destek metni üretir. Takip yolunu yanıt ve güven düzeyine dayalı kurallar belirler. Hazır örnek model çağırmaz. Gerçek öğrenci bilgisi girmeyin.

## Materyal karşılaştırma

**Suyun yolculuğu** iki sabit soruyla açılır. Metin değişirse hazır yanıtlar eklenmez. Bilgisayarda **AI ile üret** seçeneğiyle kaynağı doğrulayıp yerel kuyruğu başlatın. Kaynak ve üretim sunucuda bir proje olarak saklanır. Sonucu kontrol edip **Materyale uygula** ile taslağı değiştirin. JSON indirme ve yükleme model çalıştırmaz.

## Bileşenler

- [Web, belge okuma ve telefon kamerası](docs/ceyhun.md) — frontend, backend/documents ve backend/phone.py
- [Proje, kuyruk, onay ve çıktı](docs/şeyda.md) — /api/v1, SQLite ve backend/main.py
- [Kalite ve baskı](docs/validation-output.md) — backend/quality ve backend/output
- [AI ve Expo istemcisi](docs/mobil.md) — backend/ai ve mobile. Eski mobil API backend.api.main ayrı bir veritabanıyla korunuyor. Bu servisi ortak web sunucusuyla aynı portta çalıştırmayın. Mobil denemeleri için kendi bilgisayarınızda 127.0.0.1 kullanın.

Modül notlarındaki eski bağımsız çalıştırma komutları yerine ortak web demosu için kökteki start.ps1 dosyasını kullanın. Dalların birleşmesi tüm istemcilerin aynı kayıtları paylaşması anlamına gelmez.

## Kontrol

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m backend.spec
npm.cmd --prefix frontend run check
npm.cmd --prefix mobile ci
Push-Location mobile
.\node_modules\.bin\tsc.cmd --noEmit
Pop-Location
```


### Bireysel çalışma süresi

Bireysel yanıtlar çalışma tamamlanınca veya “Çalışmayı bırak ve sil” seçilince silinir. Yarım kalan bireysel oturumlar son işlemden 24 saat sonra zaman aşımına uğrar. Süreyi sunucuda `PAYDA_SOLO_TTL_SECONDS` ile saniye cinsinden ayarlayabilirsiniz. Temizlik sunucu başlangıcında, yeni bireysel çalışmada, yanıt alındığında ve dakikada bir yapılır. Zaman damgası olmayan eski oturumlarda süre ilk geçişte başlar. Sınıf oturumları bu süreden etkilenmez.
