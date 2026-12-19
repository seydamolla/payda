# PAYDA atölye entegrasyonu

Tüm yollar `/api/v1/learn` altında. Şema `contracts/openapi.yaml` dosyasında. Eski `/draft`, `/solo` ve elle yayın akışı korunuyor.

## Öğretmen ekranı

1. Tarayıcıda `crypto.randomUUID()` ile bir üretim anahtarı oluştur. Yenilemede işi takip etmek için anahtarı ve iş kimliğini sekme oturumunda tut. Anahtarı URL, QR, hata kaydı veya öğrenci ekranına koyma.
2. `POST /generations` çağrısında `X-Generation-Key` ve her yeni işlem için ayrı bir `Idempotency-Key` gönder. Gövde `{"source":"...","goal":"..."}` biçimindedir. Kaynak 3–4500, hedef 3–200 karakterdir. PDF için önce mevcut `POST /api/documents/extract` çıktısını öğretmene kontrol ettir. Kaynağı sessizce kesme.
3. 202 yanıtının `Location` adresine aynı üretim anahtarıyla 2 saniyede bir GET gönder. Durum `QUEUED`, `RUNNING`, `SUCCEEDED`, `FAILED` veya `CANCELLED` olur. `progress` tamamlanan aşamayı yaklaşık gösterir. Kalan süreyi ifade etmez. Başarısızlıkta `stage` ve `error` göster, editörü koru.
4. Bağlantı koparsa aynı gövde ve aynı iki anahtarla tekrar gönder. Farklı gövde aynı işlem anahtarıyla 409 alır. Başarısız işi yeniden başlatırken yeni işlem anahtarı kullan. Toplam 8 aktif işten sonra 429 döner. Tek sunucu sürecinde tek atölye işçisi çalışır. Yeniden başlatmada yarım işler baştan alınır.
5. `DELETE /generations/{job_id}` ile iptal et. Sürmekte olan Ollama çağrısı bitene kadar işçi meşgul kalabilir. Geç gelen sonuç yayımlanmaz. Başarılı veya başarısız işin iptali 409 verir. İptal ve başarısızlıkta kaynak silinir. Tamamlanmış iş kayıtları 24 saatten sonra temizlenir. Yayımlanmış sınıf, kapanana kadar öğretmenin onayladığı alıntıları içerir.
6. `GET /generations/{job_id}/sources` yanıtındaki `blocks` boş olmayan kaynak satırlarıdır. `by_step` mevcut alıntıları gösterir. Bunlar modelin gerçekten okuduğu tokenların kaydı değildir. Eksik bağlantıyı öğretmene göster. Otomatik eşleme şu an doğrudan yüzde hesabının doğrulanabilen tutar ve oran çiftlerinde var. Diğer konularda Talha'nın sağlayacağı bağlantıları veya öğretmenin seçimini kullan.
7. `POST /publish` ile `generation_id`, `name`, `lesson`, `approved` ve gerekli `reviewed` aşamalarını aynı üretim anahtarıyla gönder. Bağlı yayında her mevcut sorunun `source_refs` dizisinde en az bir `{"block_id":"B1","excerpt":"kaynakta aynen geçen ifade"}` olmalı. Sunucu alıntının o satırda bulunduğunu denetler. Anlam ve kazanım incelemesi ayrıca gerekir. Kaynak bağlantısı olmayan eski elle yayınlar çalışır.
8. Formu düzenlerken `concept_id`, `source_refs`, `wrong_tags` ile yanılgıların `hint` ve `follow_up` alanlarını koru. Şık değişirse etiketini ve ipucunu tekrar incele. Yayın dönen `key` sınıfın `X-Owner` anahtarıdır. Üretim anahtarıyla karıştırma.

## Öğrenci ve rapor

`POST /answer` için `X-Attempt` kullan. Öğrenciye `feedback.note`, varsa `feedback.hint` ve `feedback.support` alanlarını ayrı ayrı, güvenli metin olarak göster. Model ipucu üretemezse genel destek kalır. Öğretmen notları öğrenciye dönmez. Yanlış takip sorusu önceliklidir. İlk cevaptan emin olanlarda ilk yanlış, diğerlerinde en son sade soru yanlışı öncelik kazanır. Doğru ve emin öğrenci doğrudan uygulamaya geçer.

`GET /rooms/{code}?include_insights=true` için `X-Owner` kullan. Bu parametre eski sınıflarda da metrikleri açar. Birim oturumdur. Yanlış seçim sayıları devam edenleri de kapsar. Aşağıdaki metrikler yalnız tamamlanan oturumları içerir.

- `outcomes` aynı oturumun ilk ve son cevabını dört grupta sayar.
- `recovery` ilk soruyu yanlış yanıtlayanlar arasında son soruyu doğru yanıtlayanların oranıdır. Örneğin `{"eligible":10,"successful":6,"rate":0.6}` için “10 oturumun 6’sı (%60)” göster. Payda sıfırsa oran `null` olur ve “Henüz veri yok” gösterilir.
- `transfer_by_route`, `transfer_by_confidence`, `transfer_by_misconception` aynı biçimde grup bazında son soru başarısı verir. Güven ve yanılgı ilk yanıta aittir. Oranlar desteğin nedensel etkisini kanıtlamaz.
- `wrong_choices_by_step` ve `selected_options` aşama ve etiket üzerinden eşleştirilir. Eksik grup, o aşamada kayıt olmadığı anlamına gelir.

## Birleştirme

Yeni dal güncel main tabanlıdır. Eski feat/seyda-grounded-ai dalını toplu birleştirmeyin. İpucu alanları yeni sözleşmeye taşındı. Talha model ve kaynak üretimini, Hasan anlam kontrollerini ve regresyon testlerini, Ceyhun öğretmen ve öğrenci ekranlarıyla tarayıcı testini yeni sözleşmeye göre karşılaştırmalı. Birleşimden sonra `python -m backend.spec` ve `python -m pytest -q tests backend/tests` çalıştırılmalı.
