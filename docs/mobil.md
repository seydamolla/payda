# PAYDA V4

PAYDA, öğretmenin kendi ders kaynağını ve öğrenme hedefini kullanarak aynı sınıftaki farklı öğrenme ihtiyaçlarına uygun etkinlikler hazırlamasını sağlayan, yerel yapay zekâ destekli bir eğitim uygulamasıdır.

Bir öğrenme hedefi için standart ve destekli içerik oluşturulur. Öğretmen öğrencilerin ihtiyacına göre anlatım dilini, kısa yönergeleri, işlem basamaklarını, ipuçlarını, kavram sözlüğünü ve sayfa düzenini belirler. Onaylanan materyaller kâğıt üzerinde veya sınıf tahtasında kullanılabilir.

## Öğretmen akışı

1. **Çalışma oluştur:** Ders, sınıf düzeyi, dil, süre ve soru sayısını belirle.
2. **Kaynak ekle:** Metin, fotoğraf veya PDF yükle. Çıkarılan kaynak bloklarını düzenle ve doğrula.
3. **Hedef ve destekleri seç:** Öğrenme hedefini yaz. Standart ve destekli sürüm için gerekli uyarlamaları seç, yerel modeli çalıştır.
4. **İncele ve onayla:** Oluşturulan içeriği, kaynak referanslarını ve kalite bulgularını kontrol et. Gerektiğinde soruları düzenle veya yeniden üret.
5. **Çıktı al:** Onaylı sürümden öğrenci çalışma kâğıdı, tahta görünümü ve ayrı öğretmen cevap anahtarı oluştur.

## Mimari

```mermaid
flowchart LR
    A[React Native / Expo] --> B[FastAPI /api/v1]
    B --> C[Kaynak işleme]
    B --> D[Yerel AI motoru]
    D --> E[Ollama]
    B --> F[(SQLite)]
    B --> G[PDF çıktıları]
```

| Bileşen | Görev |
|---|---|
| `mobile/` | Expo ve React Native öğretmen arayüzü, yerel taslaklar |
| `backend/api/` | FastAPI, proje ve kaynak yönetimi, iş kuyruğu, sürüm kontrolü, onay ve çıktılar |
| `backend/ai/` | Model seçimi, kavram çıkarımı, içerik üretimi, doğrulama ve model karşılaştırma |
| SQLite | Öğretmen çalışmaları, kaynak blokları, içerik sürümleri ve çıktı kayıtları |
| Ollama | Yerel dil modeli çalıştırma |

Mimari, `PAYDA_V4_Mimari.pdf` belgesindeki ders bağımsız üretim ve tek öğretmen iş akışı üzerine kurulmuştur. Mevcut istemci Expo ile geliştirilmiştir. Kurulumdan sonra model ve API aynı cihazda veya okulun yerel ağında çalışabilir.

## Kurulum ve çalıştırma

Gereksinimler arasında Python 3.11+, Node.js, npm ve Ollama bulunur. Yerel bir model önceden indirilmiş olmalıdır.

### Backend

Repo kök dizininde aşağıdaki komutları çalıştırın.

```bash
python -m pip install -r backend/requirements.txt
ollama list
```

Henüz uygun bir model yoksa Ollama üzerinden örnek bir model indirilebilir.

```bash
ollama pull qwen3:8b
ollama pull bge-m3:latest
```

Ollama çalışırken API'yi başlatın.

```bash
python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
```

- Sağlık kontrolü: `http://localhost:8000/health`
- API dokümantasyonu: `http://localhost:8000/docs`
- Yerel veriler: `backend/.data/` (`PAYDA_DATA_DIR` ile değiştirilebilir)

### Mobil uygulama

Ayrı bir terminalde çalıştırın.

```bash
cd mobile
npm install
npm start
```

Varsayılan API adresi `http://localhost:8000/api/v1` değeridir. Telefonda localhost telefonun kendisidir. Fiziksel cihaz için sunucunun --host değerini güvenilir yerel ağdaki bilgisayarın IP adresine ayarlayın. Fiziksel telefonla test ederken bilgisayar ve telefonu aynı yerel ağa bağlayın. PowerShell'de Expo'yu başlatmadan önce bilgisayarın gerçek IP adresini kullanarak ayarlayın.

```powershell
$env:EXPO_PUBLIC_API_BASE_URL = 'http://192.168.1.100:8000/api/v1'
npm start
```

Model ve bağımlılıklar kurulduktan sonra ders hazırlama işlemleri internet bağlantısı gerektirmez. Mobil istemcinin üretim sırasında yerel API'ye erişmesi gerekir.

## Geliştirme ve test

```bash
# Repo kök dizininde
python -m pytest backend/tests

# Mobil uygulamada
cd mobile
npm run typecheck
npm run lint
npm test
```

## Mevcut durum ve geliştirme kapsamı

- Metin, görsel ve PDF kaynakları, 10 MB dosya ve 5 sayfa PDF sınırıyla desteklenir. PDF metni çıkarılabilir. Görsel ve taranmış PDF için öğretmen metni elle doğrular veya girer.
- Yerel model ile standart ve destekli içerik, kaynak referansları, kalite bulguları ve öğretmen onayı uygulanmıştır. Öğrenci çıktıları ile öğretmen cevap anahtarı ayrı üretilir.
- Çevrimdışı taslaklar ve sürüm uyuşmazlığı kontrolü uygulanmıştır. Üretim ve onay için yerel API bağlantısı gerekir.
- Otomatik OCR, farklı ders ve dil senaryolarında kapsamlı pedagojik değerlendirme ve düşük donanım performans testleri sonraki geliştirme konularıdır.
- Model çıktılarındaki ipucu ve işlem basamakları öğretmen incelemesi gerektirir. Hedeflenen üretim süresi ve içerik doğruluğu saha testleriyle ölçülecektir.

PAYDA öğretmenin eğitim materyali hazırlama sürecini destekler. Öğrencilerin öğrenme ihtiyaçlarına uygun uyarlamaları seçme ve içeriği onaylama yetkisi öğretmene aittir.

## Servis ve veri sahipliği

| Bileşen | Adres ve sağlık kontrolü | Kimlik | Verinin sahibi |
| --- | --- | --- | --- |
| Web ve atölye, `backend.main:app` | 127.0.0.1:8231, `/api/v1/health` | Sunucunun verdiği proje UUID’si, sınıfta `X-Owner` ve `X-Attempt` | `PAYDA_DB` veya `data/payda.sqlite` |
| Atölyeye QR ile katılım | 8232, geçici erişim | `X-Payda-Session` ve atölye oturumu | Web atölyesinin kayıtları |
| Web materyal kitaplığı | Tarayıcı | Tarayıcı profili ve site adresi | IndexedDB, `payda-materials` |
| Mobil uygulama, `backend.api.main:app` | 127.0.0.1:8000, `/health` | Mobil servisin proje kimliği ve revizyonu | `PAYDA_DATA_DIR` (varsayılan `backend/.data`) içinde `payda_v4.sqlite3`, `uploads` ve `exports` |

Aynı ders adı iki serviste bağımsız projeler oluşturur. Tarayıcı taslağını sunucuya aktarırken dönen kimliği saklayın. Bir servisin proje kimliğini diğerine göndermeyin. Sınıf anahtarları kalıcı kullanıcı hesabı sağlamaz. Ortak depoya geçiş için önce yedek, kimlik eşlemesi, taşıma ve geri dönüş planı gerekir.

Mobil üretimde hedef, baş ve son boşluklar temizlendikten sonra 5–800 karakter olmalı. Sınır dışındaki istekler kuyruğa girmeden 422 döner.


### Sunucuyu doğrulama

Expo, kayıt ve eşitleme öncesinde yapılandırılmış adresin `/capabilities` yoluna içeriksiz bir GET gönderir. Mobil API yanıtında `payda-mobile`, `projects` ve `sync-draft` beklenir. Eski bir servis çalışıyorsa mobil API’yi de güncelleyin. Web atölyesi `payda-web` döndürür. Yanlış servise kayıt veya taslak gönderilmez.

Android telefonda localhost cihazın kendisidir. USB hata ayıklaması yetkilendirilmişse bilgisayarda `adb reverse tcp:8000 tcp:8000` çalıştırıp mobil API için `http://127.0.0.1:8000/api/v1` kullanın. Güvenilir yerel ağda `EXPO_PUBLIC_API_BASE_URL` değerini kendi bilgisayarınızın erişilebilir mobil API adresine ayarlayın ve Expo’yu yeniden başlatın. Web QR katılımı ayrı bir oturumdur. Bu kontrol otomatik proje aktarımı sağlamaz.
