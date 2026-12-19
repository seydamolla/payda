# PAYDA · Backend · 2. adım

Tek bilgisayarda, örnek verilerle geliştirme. Veri akışı: Project → Source → Block → Job → Revision.
Her ders adı serbesttir. Mobil istemcinin mevcut sınıf ve dil seçenekleri geçerlidir.

## Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m backend.spec
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

API belgesi http://127.0.0.1:8000/docs adresindedir. Çevrimdışı sözleşme contracts/openapi.yaml dosyasında.
SQLite dosyası data/payda.sqlite, alternatif konum için PAYDA_DB kullanılır. Testler geçici dosya kullanır.

## İlk deneme

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
Invoke-RestMethod "$base/health"
$project = Invoke-RestMethod -Method Post -Uri "$base/projects" -ContentType 'application/json; charset=utf-8' -InFile contracts/project.json
Invoke-RestMethod "$base/projects/$($project.id)"
```

POST /projects için base_rev=0 gönderin. Yanıt 201, rev=0, status=DRAFT ve sources=[] içerir.
GET /projects?limit=50&offset=0 doğrudan dizi döner. En yeni kayıtlar önce gelir, limit en fazla 100.
DELETE /projects/{id} proje ve içindeki kaynakları siler, deleted=true döner.

POST /projects/{id}/sources örneği

```json
{"base_rev":0,"kind":"text","text":"Kıyılarda yıllık sıcaklık farkı daha düşüktür."}
```

201 yanıtı Source nesnesidir. Her dolu satır bir blok olur. Projeyi GET ile yenileyin.
PUT /projects/{id}/sources/{sid} için base_rev ve tüm blocks listesini gönderin.
Her blok id, order, text, included, teacher_confirmed alanlarını taşımalıdır.
Dahil edilen en az bir blok varsa ve seçili blokların hepsi onaylıysa SOURCES_READY olur.
Bu durum çıktı veya baskı onayı değildir. Her kaynak yazımı proje sürümünü bir artırır.

404 kayıt yok, 409 eski sürüm (current_rev ile yenileyin), 422 geçersiz istek, 503 veritabanı meşgul.
Hata türü urn:payda:http:{durum}. Kırıcı değişiklikler /api/v2 altında planlanır.

## Üretim kuyruğu

Tek Uvicorn süreci kullanın. Ollama yerelde 127.0.0.1:11434 üzerinde çalışmalı.
Varsayılan model qwen3:4b-instruct. Başka bir yerel model için PAYDA_MODEL ayarlanabilir.
Geçici veritabanında bir Türkçe sorusu üretmek için depo kökünde çalıştırın.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m examples.queue_demo
```

SOURCES_READY durumundaki projenin son rev değerini ve destek tercihlerini alın.
POST /api/v1/projects/{id}/generate için örnek gövde aşağıdadır.

```json
{"base_rev":2,"learning_goal":"Metindeki neden sonuç ilişkisini açıklamak","support_preferences":{"standard":{},"supported":{"step_by_step":true}}}
```

Aynı isteği tekrar gönderirken aynı Idempotency-Key başlığını kullanın.
202 yanıtındaki job_id ile GET /api/v1/jobs/{job_id} çağırın.
QUEUED ve RUNNING sırasında bekleyin. SUCCEEDED olunca projeyi yeniden okuyun.
current_revision içinde iki sürüm ve öğretmen yanıtları bulunur. Bu veri yalnızca öğretmen içindir.
Kaynak alıntısı kontrol edilir. Anlam ve pedagojik uygunluk öğretmen incelemesi gerektirir.

DELETE /api/v1/jobs/{job_id} görevi iptal eder. Başlamış model isteği bir süre daha sürebilir.
İptal edilen veya kaynağı değişen görevin sonucu kaydedilmez.
Geçersiz çıktıda en fazla üç deneme yapılır. Çalışma sınırı sırada bekleme hariç 85 saniyedir.
Yeniden başlatmada sıradaki işler devam eder. Yarım kalan işler FAILED olur.
FAILED veya CANCELLED sonrasında güncel sürümle yeni bir istek anahtarı kullanın.

## Sınırlar

Kimlik doğrulama, istek kotası ve ağ üzerinden kullanım bu yerel aşamada yok.
Gerçek öğrenci verisi kullanmayın. Telefonda localhost bilgisayara bağlanmaz.
Dosya yükleme ve OCR Ceyhun ile entegre edilecek. Ekip modeli, kapsamlı kalite denetimi, etkinlik onayı ve PDF henüz bağlı değil.
