# PAYDA · Backend · 1. adım

Tek bilgisayarda, örnek verilerle geliştirme. Veri akışı: Project → Source → Block.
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

## Sınırlar

Kimlik doğrulama, istek kotası ve ağ üzerinden kullanım bu yerel aşamada yok.
Gerçek öğrenci verisi kullanmayın. Telefonda localhost bilgisayara bağlanmaz.
Dosya yükleme ve OCR Ceyhun ile entegre edilecek. Yapay zekâ, görev kuyruğu, etkinlik onayı ve PDF henüz bağlı değil.
