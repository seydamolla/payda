# PAYDA · Backend · 5. adım

Tek bilgisayarda, örnek verilerle geliştirme. Veri akışı: Project → Source → Block → Job → Revision.
Her ders adı serbesttir. Mobil istemcinin mevcut sınıf ve dil seçenekleri geçerlidir.

[Gelecek işler — Kişiselleştirme](docs/gelecek-isler.md) ilk görevler tamamlandıktan sonra değerlendirilecek.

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

## Öğretmen incelemesi

Tüm yollar /api/v1/projects/{id} altında. Yazarken son base_rev değerini gönderin.
409 durumunda projeyi tekrar okuyun. Aşağıdaki örneklerde kimlikleri projeden alın.

1. PATCH /revisions ile soru metni, seçenekleri, öğretmen yanıtı veya kilidi değiştirin.
   Örnek gövde `{"base_rev":3,"variant_kind":"standard","item_id":"<uuid>","is_locked":true}`.
   Kilit açma işlemini ayrı gönderin. Kilitli soru varsa toplu üretim engellenir.
2. Tek soruyu yenilemek için /generate gövdesine regenerate_item_id ve variant_kind ekleyin.
   Mevcut hedefi ve destek tercihlerini koruyun. Sadece seçilen soru değiştirilir.
   İki sürümün aynı beceriyi ölçtüğünü öğretmen yeniden kontrol etmelidir.
3. POST /checks ile kaynak alıntısını, soru biçimini ve bazı doğrudan yanıt sızıntılarını kontrol edin.
   Gövde olarak yalnızca base_rev gönderin. Engelleyici hatalar metin düzeltilerek giderilir.
4. POST /findings/{fid}/review için base_rev, status (RESOLVED veya ACKNOWLEDGED)
   ve boş olmayan rationale gönderin. Ardından projeyi yenileyin.
5. POST /approve için yalnızca base_rev gönderin. Açık bulgu kalmadıysa durum APPROVED olur.
   Baskı için ilgili sürümün approved_rev ile aynı olması gerekir.

İçerik değişirse inceleme tekrar açılır. Kaynak değişikliği kilitli sorular dahil mevcut
taslağı ve onayı kaldırır. Eski sürümlerin arşivi tutulmaz. Onay yerel bir iş akışı
durumudur. Kullanıcı kimliği doğrulanmaz.

## Sınırlar

Kimlik doğrulama, istek kotası ve ağ üzerinden kullanım bu yerel aşamada yok.
Gerçek öğrenci verisi kullanmayın. Telefonda localhost bilgisayara bağlanmaz.
Dosya yükleme ve OCR Ceyhun ile entegre edilecek. Ekip modeli ve kapsamlı kalite denetimi henüz bağlı değil.

## Kalite deneyi

Qwen örnek çalıştırmada standart soru olarak “Neden kitapları çantasına koydu?”,
destekli soru olarak “Kitapları neden çantasına koydu?” üretti. İkisi de biçim
kontrolünü geçti. Yalnız sözcük sırasının değişmesi adım adım destek sağlamaz.
Öğretmen incelemesinde bu çifti düzenleyin. Gelecekteki kalite modülü için
bu örneği yetersiz destek olarak değerlendirin.

## PDF ve baskı

Arial veya DejaVu Sans gereklidir. Örnekleri üretmek için proje kökünde
`python -m examples.print_demo` çalıştırın. Kurgu sorularla hazırlanan dosyalar
output/pdf altında oluşur. Bu örnek komutu gerçek projeleri okumaz.

Onaylı projenin güncel rev değerini kullanın. Aşağıdaki yollar /api/v1 altındadır.

1. POST /projects/{pid}/exports/preview isteği için
   `{"base_rev":5,"kind":"student_pdf","variant_kind":"supported"}` gönderin.
   PDF doğrudan döner. Diğer öğrenci sürümü standard olarak seçilir.
   board ve teacher_key için variant_kind göndermeyin. Tahta standart soruları,
   anahtar iki sürümün soru ve yanıtlarını ayrı sayfalarda gösterir.
2. POST /projects/{pid}/exports için aynı gövdeye preview_confirmed (true)
   ve copy_count (1–100) ekleyin. Bu onay istemcinin beyanıdır.
   PDF tek nüshadır. Kopya adedi yazdırma ayarıdır. page_count tek nüsha içindir.
3. Dönen download_url adresinden PDF dosyasını alın. Sunucu yalnız bağlantı
   bilgilerini saklar ve indirmede onaylı sürümü yeniden denetler.
   Değişen projelerde bağlantı geçersiz olur. İndirilmiş dosyalar cihazda kalır.

Öğrenci ve tahta çıktısına öğretmen yanıt alanı, kaynak ve inceleme gerekçesi
aktarılmaz. Soru veya seçenek içine yazılan içeriği öğretmen kontrol etmelidir.
Kimlik doğrulaması yoktur. Yerel öğretmen uygulamasını öğrencilere açmayın.
Başlıklar Türkçedir. Arapça ve yazı tipinde bulunmayan karakterler için 422 döner.

## Ortak plan ve soru eşleştirme

POST /api/v1/projects/{id}/generate çağrısında isteğe bağlı plan nesnesi kullanılabilir.
Öğretmenin onayladığı kaynakta aşağıdaki örnekteki iki ifade bulunmalıdır.

```json
{
  "base_rev": 2,
  "learning_goal": "Eşit paylaşma problemini çözmek",
  "support_preferences": {"standard": {}, "supported": {"step_by_step": true}},
  "plan": {
    "skill": "Bölme",
    "concepts": ["Eşit paylaşma"],
    "protected_facts": ["32 kitap", "4 rafa"]
  }
}
```

Sunucu hedefi ve kaynakta rakamla yazılı sayıları plana ekler. plan verilmezse de çalışır.
Korunacak her ifade onaylı metinde ve üretilen alıntıların en az birinde aynen bulunmalı.
Bu kontrol bilginin soruda doğru kullanıldığını kanıtlamaz. Beceri ve kavramlar öğretmen
girdisidir. Anlamsal doğruluk, işlem sonucu ve ipucunun faydası öğretmence değerlendirilir.

GET ile current_revision.pedagogical_plan okunur. İki sürümün items kayıtlarını
family_id ile eşleştirin. Her öğenin kendi id değeri düzenleme ve kilit için korunur.
Eski kayıtlarda alanlar ilk düzenlemeye kadar boş olabilir.
Yerel model ana soru ve yardımcı adım üretir. Sunucu destekli metne aynı soruyu ekler.
Sadece kelime sırasını değiştiren çiftler, farklı rakam kümeleri veya kaynaksız
sayılar engellenir. Sayı kontrolü birim, işaret, tekrar sayısı veya aritmetik kontrolü değildir.

Tek yenilemede plan göndermeyin. Soru metni dışında aile, seçenekler, alıntı ve yanıt
korunur. Öğretmen yanıtı değiştirirse iki sürüm de güncellenir. Eş soru kilitliyse
değişiklik 409 ile reddedilir. Hedef değişince önceki beceri temizlenir ve inceleme
yeniden açılır. Arayüz bu ortak yanıt davranışını öğretmene bildirmelidir.

## 5. adım kontrolü · 1.4.1

- Her soru çifti aynı sırayı, alıntıyı ve öğretmen yanıtını paylaşır.
  Sayılar ilgili alıntıda aranır. Kilitli soru varken hedef değiştirilemez.
- ALIGNMENT, ortak konu sözcüğü bulunamadığında veya yönlendirme çok genel
  olduğunda öğretmen kararı ister. Bu sözcük tabanlı bir uyarıdır.
- İki kısa cümlede farklı yılların “1932 yılında” biçiminde verildiği tek soruluk
  Türkçe kronoloji örneklerinde modelin seçtiği bloktan soru ve anahtar kuralla üretilir.
  Başka tarih biçimlerinde aynı doğruluk garantisi yoktur.
- Tek soru yenileme diğer kalite bulgularını silmez. Öğretmen onayı ve çıktı
  istekleri kontrolleri yeniden çalıştırır. Baskı sırasında sürüm değişirse 409 döner.

Deneme verileri ve kalan sınırlamalar [kontrol notunda](docs/adim-5-kontrol.md).
