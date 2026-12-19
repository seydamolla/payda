# PAYDA düzeltme planı · 19 Aralık 2026

**Hedef** — Önceki incelemenin 16 maddesini, küçük tutarsızlıkları ve eksik testleri tek sorumluya bağlamak. Başlangıç sürümü `d6a9791`. Bu liste iş dağılımıdır. Hiçbir kutu çözüm kanıtı olmadan işaretlenmez.

**Dayanak** — [Ekip görevleri](../../ekip.md) · [Rapor sözleşmesi](../../classroom-rapor.md) · [Prova](../../atolye-prova.md) · [Başlangıç akışı](../../../README.md). FastAPI ve SQLite üzerinde iki ayrı servis, Next.js materyal ekranı, statik atölye ve Expo mobil istemcisi var. Ortak web sunucusu `backend.main`, mobil servis `backend.api.main`. Yerel demo sınırını koruyun. Gerçek öğrenci verisi kullanmayın.

**Kanıt** — D = önceki veya bu incelemede çalıştırıldı, M = taklit modelle üretildi, K = koddan görüldü, R = risk, önce tekrar üret, G = geliştirme veya kapsam kararı. P0 veri ve cevap doğruluğu, P1 akış ve entegrasyon, P2 küçük uyumsuzluk veya iyileştirme. # numaraları önceki incelemeye gider. Bir işin kutusunu kapatmak için önce belirtilen karşı örneği test edin, düzeltin, aynı testi ve ilgili paketi tekrar çalıştırın, bağımsız inceleme ve sonuç kaydını ekleyin. G işlerinde mevcut davranışı belgeleyip ekip kararıyla değiştirin.

## Ortak sözleşme v1 ve paralel çalışma

- Şeyda `backend/learning.py`, `backend/main.py`, `backend/api/` ve entegrasyon testlerini sahiplenir. Hasan `backend/quality/`, `backend/generation.py` ve doğrulama testlerini yazar. Talha `backend/tutor.py`, `backend/ai/` ve mobil istemciyi değiştirir. Ceyhun `frontend/`, tarayıcı testleri ve README’yi düzenler. Aynı dosyaya iki kişi yazmasın.
- **İlk tur** — Şeyda S1/S2/S5, Hasan H1/H2, Ceyhun C1/C2 ve Talha T1/T4 ile paralel başlar. Şeyda ve Ceyhun proje isteğini, Hasan ve Talha hesap örneklerini ilk turda paylaşır. Talha mobil kayıp risklerini de P0 sırasında kapatır.
- **Devir** — H1 → T1, H3 → T2/S3, H4 → T3/S4, S5 → C3, S1 → C4. Beklerken örnek yanıtla test yazılabilir. Sözleşme değişirse iki tarafın testini birlikte yenileyin. Her devirde iş kodu, sürüm, örnek girdi, beklenen sonuç, gerçek sonuç ve kalan engeli yazın.
- **Uyumluluk** — Eski derslerde `plain`, `reading`, `misconceptions` ve `wrong_tags` olmayabilir. Mevcut `wrong_choices` ilk soruyu kapsar. Yeni kırılım için isteğe bağlı `wrong_choices_by_step` önerilir. Her adım mevcut `{id, ad, count}` dizisini kullanır. Eski istemcileri kırmayın. Web ve mobil veritabanlarını kendiliğinden birleştirmeyin.
- **İnceleme odağı** — Yanlış matematik anahtarı H1, kaynaksız çıktı H3, kilitli puan H4, proje değişiminde eşitleme T4 ve yarım oturum S1. İncelemeyi yazardan başka biri yapar. Şeyda ↔ Ceyhun, Hasan ↔ Talha.

## Şeyda · sınıf, servisler ve entegrasyon

Testler — `tests/test_classroom_api.py`, `tests/test_workshop.py`, `tests/test_jobs.py`, `backend/tests/test_api.py`.

- [ ] **S1 · P1 · D · #15** — `backend/learning.py:255–286` içinde ilk soru etiketleri tüm oturumlardan, dinleme yalnız tamamlananlardan geliyor. Kapsamı belgeleyip adım kırılımını ekle. Dört yanlışla biten bir oturum ve yarıda kalan bir oturumda ilk adım toplamı 2, sonraki her adım 1, tamamlanan 1 olmalı. Etiketsiz yanlışları etiketli gibi sayma.
- [ ] **S2 · P2 · K** — `backend/learning.py:57,197–208,246–295` içinde katılım, rapor ve silme aynı sınıf kodu normalizasyonunu kullansın. Harf içeren kodu küçük harf ve çevresinde boşlukla dene. Doğru anahtarla aynı sayılar gelmeli, yanlış anahtar 403 vermeli, silme oturum bırakmamalı.
- [ ] **S3 · P0 · K · #3** — `backend/api/service.py:145–161` yalnız referans varlığını kontrol ediyor. H3 verileriyle geçersiz, dışlanmış veya başka kaynağa ait blokları saptayıp onayı durdur. Geçerli iki referans da korunmalı.
- [ ] **S4 · P0 · K · #4** — `backend/api/service.py:331–386` aynı varyantın eski anahtarlarını soru kimliğiyle korusun. T3 ardından yeniden yüklenen öğretmen çıktısında değişmeyen 25 puan, açıklama ve ölçüt birebir kalmalı. Düzenlenen soruya eski ölçüt taşınmamalı.
- [ ] **S5 · P1 · K · #2** — `backend/main.py:103–170`, `backend/schemas.py:96`. Ceyhun’a çalışan proje → kaynak → üretim → iş → revizyon örneği ver. Sunucu kimliği ve güncel `base_rev` ile 202, eski sürümle 409 ve geçersiz istekle 422 için sözleşme testi yaz.
- [ ] **S6 · P1 · K** — `backend/api/schemas.py:178` hedefi 1–800, `backend/ai/schemas.py:226` en az 5 karakter kabul ediyor. T7 ile kırpılmış 5–800 aralığında anlaş. 4 ve 801 karakterde kuyruğa iş eklenmemeli, 5 ve 800 geçmeli.
- [ ] **S7 · P1 · G** — `docs/şeyda.md` ve `docs/mobil.md` içinde servis, port, kimlik ve veri sahipliği tablosunu güncelle. İki ayrı serviste aynı adlı projeyi açıp bağımsızlıklarını doğrula. Ortak kayıt istenirse taşıma, yedek ve geri dönüş kararı ayrı alınmalı.
- [ ] **S8 · P1 · K · #10, #15** — `docs/classroom-rapor.md` içinde eksik `routes.reading`, dinleme ve yanlış kapsamlarını güncelle. Dört yol için deneme yap. Yolların toplamı tamamlanan oturum sayısına eşit olsun. Eski sınıfın raporu ve silme sonrası erişim testleri geçsin.

## Hasan · doğruluk, öğrenme kuralları ve kalite testleri

Testler — `tests/test_numbers.py`, `tests/test_fidelity.py`, `tests/test_planning.py`, `tests/test_tutor_tags.py` ve yeni `tests/test_diagnostic_regressions.py`. Atölye ve API bağlantılarını Talha ve Şeyda kendi dosyalarında yapar.

- [x] **H1 · P0 · D · #1** — `backend/quality/numeric_checker.py` içinde ardışık yüzde karşılaştırmalarını ayır. 100 TL, %20 zam, %20 indirim için son fiyat 96, indirim 24, net azalma 4 TL. Belirsiz hedefte kesin sonuç verme. T1 için doğru ve yanlış anahtar çiftlerini teslim et.
- [x] **H2 · P0 · R · #1** — Aynı testlere farklı taban, iki ürün, ondalık oran, iki TL tutarı, virgül ve nokta ekle. 100 TL’ye önce %20 zam, sonra ilk fiyatın %20’si kadar indirim sonucu 100 TL olmalı. Tanınmayan metin 96 diye doğrulanmamalı.
- [x] **H3 · P0 · M · #3** — `tests/test_fidelity.py` ve yeni karşı örneklerde boş liste, bilinmeyen kimlik, yanlış ilk blok ve geçerli ikinci blok kullan. İlk üçü doğrulanmış görünmemeli. Sonuncuda yalnız ikinci blok seçilmeli. T2 ve S3’e aynı veriyi ver.
- [x] **H4 · P0 · M · #4–5** — Yeni testte model yanıtını taklit et. Kilitli 25 puanlık tek soru yeniden üretildiğinde sayı 1, puan 25, ölçüt aynı, yeni soru çağrısı 0 olmalı. İki sorudan biri yenilenirse diğerinin anahtarı korunmalı.
- [x] **H5 · P1 · K · #9–10** — `backend/tutor.py:123–150` örneğinde sadeleştirme hem 100 → 60 hem %20 → %50 değiştiriyor. Aynı sayı, işlem ve cevapla iki farklı anlatım hazırla. Okunabilirlik artışı en az 15 puan olsun. Sonuç yalnız destek önerisi sayılsın. T8 ile birlikte `tests/test_tutor_tags.py:150–169` örnek beklentilerini yenile, eski şema testini koru.
- [x] **H6 · P1 · K · #12** — `backend/generation.py:41–60` içinde yönlendirme kalitesini kontrol et. `tests/test_planning.py` içinde yalnız “Dikkatlice oku” eklenmiş soru ile gerçek ara adım veren soruyu karşılaştır. İlkini incelemeye gönder, ikinciyi kabul et. Her ikisinde hedef, sayı, birim ve cevap korunmalı.
- [x] **H7 · P2 · G · #13** — `backend/generation.py:67–95` için iki tarihli, üç tarihli, tek tarihli ve aynı yıllı kaynakları dene. Şablon yalnız desteklenen iki olayda çalışsın. Diğerlerinde tarih eklenmesin veya olay atılmasın.
- [x] **H8 · P1 · D · #11** — `backend/tutor.py:326,375–387` üç ayrı doğru cevap istiyor, kontrol yalnız üçünün de aynı olmasını reddediyor. İki cevabı 96 TL olan taslak kontrolden geçti. Üretilen taslakta iki eşit, üç eşit ve üç farklı cevabı sınayıp T1’e ver. Eski öğretmen derslerini ayrıca koru.

## Ceyhun · web, atölye ve demo

Testler — `tests/materials.cjs`, `tests/workshop.cjs`, `tests/browser.cjs`. Yerel taslakları ve mevcut JSON alışverişini koru.

- [ ] **C1 · P1 · K · #16** — `README.md:16–20` ve `docs/atolye-prova.md` akışını güncelle. H5 sonrasında önce 100 TL, sade soruda 80 TL, sonra iki oturumda 30 ve 15 TL seç. Sırasıyla yöntem ve temel bilgi desteği gelmeli. Sade soruda 96 TL seçen üçüncü oturum okuma yoluna gitmeli. T8 örneği değişirse bu sayıları da yenile.
- [ ] **C2 · P2 · K · #8–9** — `frontend/lib/materials.ts:17–93` ve `frontend/public/atolye/app.js:356–411` içinde hazır örnek ve model kaynağı bilgisini koru. Suyun yolculuğu örneği iki sabit soru açmalı. Bir cümlesi değişen metin hazır cevap almamalı. Hazır yüzde akışı model kapalıyken çalışmalı.
- [ ] **C3 · P1 · K · #2** — `frontend/components/Review.tsx:274–284`, `frontend/lib/generation.ts:66–86`, `frontend/lib/api.ts`. S5 ile sunucu projesi ve kaynak oluştur, güncel sürümle üretimi başlat ve işi takip et. Başarıda revizyonu göster. 409, iptal, süre aşımı ve model yokluğunda içerik kaybolmasın. JSON indirme ayrı kalsın.
- [ ] **C4 · P1 · D · #15** — `frontend/public/atolye/app.js:481–536` yeni adım kırılımını göster. Eski raporda “İlk sorudaki etiketli yanlışlar” başlığını kullan. Dinlemeyi benzersiz öğrenci yerine tamamlanan oturum olarak yaz. Aynı kişi iki katılımda iki oturum görünmeli.
- [ ] **C5 · P1 · R** — `frontend/lib/indexedDB.ts:58–59,97–100,125–128` içinde eşzamanlı `DataCloneError` yakalanınca gerçek hatayı kaybetme. Blob yazımı başarısızken bayt yedeğinden aynı dosya açılsın. Eski sürüm çatışmasında yedekle üzerine yazılmasın. WebKit üzerinde tekrar dene.
- [ ] **C6 · P2 · K** — `frontend/public/atolye/app.js:646–662` ses sıraya alınınca dinlendi sayıyor. Ses başladığında işaretle. Başlamadan hata veren veya iptal edilen okumada sayaç 0, iki kez başlayan ve bitirilen tek oturumda 1 olmalı.
- [ ] **C7 · P1 · K · #10–11** — `frontend/public/atolye/app.js:357–409` içinde T8 çıktısını düzenle ve yayımla. Etiketler, yanlış seçenek sırası, sade soru ve okuma desteği korunmalı. Eski üç sorulu taslakta boş zorunlu alan açılmamalı. Öneriler tanı gibi sunulmamalı.
- [ ] **C8 · P2 · R** — `tests/workshop.cjs` ve `tests/browser.cjs` ile 360 ve 1280 pikselde öğretmen onayı, katılım, ses düğmesi, rapor ve silmeyi dene. OCR olmayan cihazda metin girişini, metin katmanlı PDF’yi ve tarama hata mesajını ayrı kaydet. Kanıtsız cihaz sonucunu geçti sayma.

## Talha · AI üretimi ve mobil istemci

Testler — `backend/tests/test_ai_engine.py`, `tests/test_readability_and_example.py`, `mobile/tests/paydaCore.test.ts`. Mobil durum geçişleri için ekran provası da yap.

- [ ] **T1 · P0 · D · #1** — `backend/tutor.py:213–279,364–435` içinde H1/H2 sonuçlarını hem üretime hem yayımlamaya bağla. İndirim tutarı için 24 TL kabul, 96 TL ret olmalı. Son fiyat sorusunda tersi geçerli. Belirsiz soruyu doğrulanmış kümesine alma. H8’deki ayrı cevap kuralını model taslağında uygula.
- [ ] **T2 · P0 · M · #3** — `backend/ai/content_generator.py:115–153,317` boş kaynak listesini yakala. İlk bloğa otomatik bağlamayı kaldır. Tekrarlar tükenince gerçek bağı olmayan soruyu onaya hazır gösterme. H3’te dört örneği de çalıştır.
- [ ] **T3 · P0 · M · #4–5** — `backend/ai/content_generator.py:184–220,370–373` içinde yeni soru gerekmiyorsa üretimi atla. Değişmeyen sorular için uydurma 10 puanlık ölçüt oluşturma. S4 ile eski anahtarları kimliğe göre taşı. H4’ü ve öğretmen çıktısını kontrol et.
- [ ] **T4 · P0 · K · #6** — `mobile/src/app/providers/ProjectWorkflowContext.tsx:167–242` içinde taslaksız B açıldığında A’nın durumunu temizle. Eşitlemeden önce proje kimliğini karşılaştır. A → B → eşitle denemesinde A gönderilmemeli, A taslağı silinmemeli.
- [ ] **T5 · P0 · R · #7** — Aynı dosyada 515–533 ve 601–627. Eşitlenmemiş metin varken başka kaynağı kaydet ve üretim başlat. Önce taslağı uzlaştır, 409 veya bağlantı kesilmesinde yerel değişikliği koru. Uygulamayı yeniden açıp metni karşılaştır.
- [ ] **T6 · P1 · K · #14** — `mobile/src/core/config/env.ts:1–8` için fiziksel telefonda yanlış yerel adres kullanılıyorsa anlaşılır yönlendirme ver. Simülatörü ve izinli cihaz bağlantısını ayrı dene. Kimlik doğrulamasız servisi dış ağa açma.
- [ ] **T7 · P1 · K** — `mobile/src/features/goals-supports/GoalsAndSupportsScreen.tsx:104–125` içinde S6 ile aynı kırpma ve uzunluk sınırlarını uygula. 4 ve 801 karakterde HTTP isteği gitmesin. 5 ve 800 karakterde doğru hedef gönderilsin.
- [ ] **T8 · P1 · K · #9–11** — `backend/tutor.py:42–84,104–161,301–336` için eski şemayı koruyarak genişletilmiş taslak üret. Sade soru ile okuma birlikte gelsin, etiketler tanımlı olsun, sade anahtar da doğrulansın. H5 ile sayıları sabit tut. Eski `_DraftLesson` alanlarını değiştirmeden ayrı genişletilmiş şema kullan. Matematik, Türkçe ve tarihte hazır örneksiz çıktı, süre ve başarısız denemeleri kaydet.

## Hasan · fix/hasan teslim kaydı

19 Aralık 2026 · Başlangıç `abfa1ae`. Bu kutular Hasan kapsamını gösterir. Diğer dallar kendi entegrasyon testlerini ayrıca çalıştırır.

| İş | Gerçek sonuç ve devir |
|---|---|
| H1–H2 | `tests/test_percent_targets.py` 41 test geçti. Yerel yayımlama denemesinde indirim tutarı için 96 TL reddedildi (422), 24 TL kabul edildi (201). İki değişimli açık TL sorularında son fiyat, indirim ve net azalma ayrıldı. Belirsiz hedef için kesin hesap verilmez. Talha T1’de bu denetimi korusun. |
| H3 | `tests/test_diagnostic_regressions.py` boş, bilinmeyen, dışlanmış ve yanlış kaynak kimliği eşleşmelerini kapsıyor. Şeyda S3 ve Talha T2 bu kontrolleri yeniden yazmadan kullansın. Geçerli blok kimliği tek başına metnin anlamca uygunluğunu kanıtlamaz. |
| H4 | Aynı pakette bütün sorular kilitliyken sıfır model çağrısı, bir soru ve öğretmen PDF’sinde 25 puan doğrulandı. Bağımsız incelemede bulunan giriş ve ikinci dil notu kaybı giderildi. Şeyda S4 ve Talha T3 için anahtarlar soru kimliğiyle taşınıyor. |
| H5 | Sade soruda aynı 100 TL, iki %20 işlemi ve 96 TL sonucu korunuyor. Okunabilirlik farkı 38,5 puan. Chrome ve WebKit profillerinde atölye ve QR öğrenci akışları geçti. Ceyhun C1’de yeni seçenekleri kullansın. |
| H6–H7 | `tests/test_planning.py` genel ipuçlarında inceleme uyarısını ve dört kronoloji senaryosunu sınadı. Uyarı mevcut inceleme adımında `backend/planning.py` içinde üretiliyor. Kronoloji biçimlendiricisinin davranışı zaten uygundu. |
| H8 | `tests/test_tutor_tags.py` yeni model taslağındaki tekrarları denetliyor. İncelemede bulunan 96 ve 96 TL eşdeğerliği ile yüzde işaretinin konumu kapsandı. Eski derslerin açılması korunuyor. |

Tam koşu 539 Python testi geçti, 2 atlandı (`tests/test_documents.py:155` Türkçe Tesseract dil paketi eksik; `tests/test_phone.py:58` ana ortamda `zxingcpp` yok, geçici `qr-lib` ile koşulduğunda `test_phone.py` + `test_workshop_phone.py` 8/8 geçti), 135 alt test geçti. OpenAPI sözleşmesi (`python -m backend.spec`), mobil (`8/8`, `typecheck`, `lint`) ve frontend (`check`) geçti.

Ek stres ve sınır-durum testlerinde bulunan açıklar giderildi:
- **H3 (`backend/api/service.py`):** İlgisiz kaynak bloğuna bağlanan sorular için ortak kavram/sayı kontrolüyle engelleyici olmayan `WEAK_SOURCE_REF` uyarısı eklendi (`test-results/ground_recheck.py`: 4/4 geçti). Ulaşılamayan `"sorun"` kökü temizlendi.
- **H4 (`backend/ai/content_generator.py`, `backend/api/service.py`):** Beklenen soru sayısından farklı sayıda üretilen varyantlar için engelleyici `QUESTION_COUNT_MISMATCH` bulgusu eklendi (onay 422 ile durdurulur; bozuk JSON tekrarında kilitli soru ve 25 puanlık anahtar korunur).
- **H6 (`backend/planning.py`):** Genel ipucu kalıbı `"Soruyu bir kez daha oku."`, `"Lütfen dikkatlice oku."`, `"Düşünerek çöz."`, `"Adım adım düşün."`, `"Dikkatli bir şekilde oku."` gibi kalıpları da yakalayacak şekilde genişletildi; somut ara adımlar uyarısız geçti.
- **H8 / H1–H2 (`backend/tutor.py`, `backend/quality/numeric_checker.py`):** Türkçe binlik ayraç (`1.000 TL` / `1000 TL` / `1.000,00 TL`) ve ön ekli para birimi (`₺96` / `96 TL`) ayrıştırması `_percentage`, `_successive`, `_answer_identity`, transfer cevap sızıntısı ve denklem kontrolünde birleştirildi; belirsiz `%1.000` oranı `REVIEW` döndürecek şekilde engellendi; 24/24 tekrar çifti reddedildi.

Diğer doğrulamalar ve ortam sınırları:
- `matrix-check.py`: 7.248 ardışık yüzde kontrolünde 0 fark; 3.249 öğrenci yolu senaryosu tamamlandı.
- `hasan-extra-routes.py`: 729 oturum geçmişinde karıştırma ve etiket eşleşmeleri geçti.
- `eval_v2` raporu (`test-results/matrix.json`): 36 temiz, 127 mutasyon, 0 kaçırılan, 0 yanlış engelleme.
- **Canlı Ollama (`qwen3:4b-instruct-2507-q4_K_M`):** Yüzde, fen ve tarih isteklerinin üçü de yaklaşık 100 sn sonra 503 döndü (`live0.json`–`live2.json`); canlı model süresi ve çıktısı doğrulanmadı.
- **Tarayıcı / cihaz sınırları:** `browser.log` ve `workshop.log` geçti; `materials-retry.log` içinde WebKit `page.reload` sırasında iç hata verdi (`WebKit encountered an internal error`). Gerçek telefon ve fiziksel yazıcı denenmedi.

## Teslim kontrolü

- [ ] Herkes kendi iş koduyla kanıt ekler. Örnek kayıt — `T3 | commit | test adı | önce 2 soru ve 10 puan | sonra 1 soru ve 25 puan | inceleyen | kalan risk`.
- [ ] Şeyda birleşik sürümde aşağıdaki komutları depo kökünden çalıştırır. Python ortamı etkin, iki istemcinin kilitli bağımlılıkları kurulu olmalı. Mobil lint yalnız kullanılmayan TypeScript değişken ve parametre kontrollerini de çalıştırır.

```powershell
python -m pytest -q -rs tests backend/tests
python -m backend.spec
npm.cmd --prefix frontend run check
npm.cmd --prefix mobile run lint
npm.cmd --prefix mobile run typecheck
npm.cmd --prefix mobile test
# Yerel üretim derlemesi 127.0.0.1:8231 üzerinde açık olmalı.
# Node için Playwright, Chrome, Chromium, WebKit ve PAYDA_FIXTURES örnek dosyalarını hazırlayın.
node tests/browser.cjs
node tests/materials.cjs
node tests/workshop.cjs
```

- [ ] Önceki ölçüm 430 Python testi geçti, 2 atlandı, 135 alt test geçti. Mobilde 8 test geçti. Atlanan testlerin adını ve nedenini yazın. Test sayısı tek başına kabul ölçütü değildir.
- [ ] Dört kişi bir öğretmen, iki öğrenci ve bir gözlemciyle hazır örnek ve yeni kaynak akışlarını ayrı dener. Bağlantı kesilmesi, eski sürüm, öğretmen anahtarı, çıktı ve silmeyi kaydeder. Canlı Ollama, WebKit, fiziksel telefon ve baskı kanıtı yoksa “denenmedi” yazın.
