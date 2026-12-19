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
ollama pull qwen2.5:7b
```

Ollama çalışırken API'yi başlatın.

```bash
python -m uvicorn backend.api.main:app --host 0.0.0.0 --port 8000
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

Varsayılan API adresi `http://localhost:8000/api/v1` değeridir. Fiziksel telefonla test ederken bilgisayar ve telefonu aynı yerel ağa bağlayın. PowerShell'de Expo'yu başlatmadan önce bilgisayarın gerçek IP adresini kullanarak ayarlayın.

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
