# PAYDA V4 · Hasan’ın doğrulama ve çıktı planı

> Uygulama sırasında superpowers:subagent-driven-development veya superpowers:executing-plans ile her işi ayrı doğrula. Tamamlanan adımı işaretle.

**Amaç** — Öğretmen aynı hedefin iki uyarlamasını inceleyebilsin, hatayı kaynağında görebilsin ve yalnız onaylı sürümü dağıtabilsin.

**Mimari** — Talha üretir, Hasan doğrular ve çıktı hazırlar. Proje sahibi sürüm, bulgu inceleme, yetki, tekrar ve onay kayıtlarını yönetir. Ceyhun öğretmen ekranını, kaynak okumayı ve tahta sunumunu bağlar. Elle girilen materyal de aynı denetimden geçer.

**Teknoloji** — Python, Pydantic, ReportLab, pytest ve pypdf. Yeni model eklemek ilk teslimin önkoşulu değil.

## Kanıt ve sınırlar

19 Aralık 2026 · hasan · 99c80bd · seydamolla/payda. Rehber s.24 ve 27’deki örnek depo ve dal yerine kullanıcının seçimi korunuyor. Rehber s.5, 8–10, 17–21, 24–29, 33, 35 ve Mimari s.5–9, 11–14 esas alındı.

Yerel testler 44 test ve 45 alt test geçti. Sentetik kümede 18 kaynak, 36 temiz sunum ve 36 bozulma var. 0 yanlış engel ve 0 kaçırma sadece bu küme için geçerli. Bozulmalar adapted_text alanında. Temiz örnekte REVIEW yanlış engel sayılmıyor. Bunlar öğretmen pilotu veya gerçek model ölçümü değil.

Rehber s.9–10 örneğinin mevcut v1 biçimine elle uyarlanmış denemesi aşağıda. B1 kaynağında ilk hafta 32, ikinci hafta 45 kitap var. İkisi de korumalı. q1 iki haftayı karşılaştırıp farkı açıklamayı istiyor. Beklenen yanıt ikinci hafta ve 13 kitap.

| Tek değişiklik | Gözlenen | Kabul ölçütü |
|---|---|---|
| Değişiklik yok | READY | Otomatik onay yok |
| Uyarlanmış metinde 45 → 54 | BLOCKED | Ayrıca kaynak konumu ve etkilenen soru görünmeli |
| Soruda ikinci hafta 45 → 54 | READY | Açıkça aynı miktar değiştiyse BLOCKED |
| Yönergede 32 ve 54’ü karşılaştır | READY | İlişki açıkça tanımlıysa BLOCKED, belirsizse REVIEW |
| Anahtarda fark 14 | READY | Doğrulanmış fark kuralında BLOCKED, çıkarım belirsizse REVIEW |

## Uygulama sırası

Her adımda önce ilgili testi ekle, başarısızlığını gör, değişikliği yap ve testi tekrar çalıştır. Her bölüm sonunda tüm paketi çalıştırıp ayrı kaydet.

### 1 · Soru ve kaynak izi

- [x] Hasan, tests/test_v4_contract.py içinde test_standard_guided_roundtrip ile rehber s.21 örneğindeki iki varyantın q1 ve B1 bağlarını, rev=4 değerini ve öğretmen anahtarını koruduğunu doğrulasın. Birden fazla kaynak referansında yalnız ilki alınmasın. Eksik referans veya kayıp sürüm engellensin.
- [x] Talha ve proje sahibiyle tam örneği karşılaştır. Rehberdeki yanıt kısaltılmıştır. Mevcut Activity tek etkinlik alıyor. backend/quality/adapter.py içinde önerilen validate_variants(job: dict, context: dict) -> dict girişini v1 validate işlevini bozmadan ekle. Kaynak metni ve koruma kurallarını sunucu sağlasın. Modelin yetki alanları reddedilsin.
- [x] backend/quality/issue_manager.py içinde bulguya sürüm, varyant, soru ailesi, kaynak blok kimliği, alan yolu, kanıt, açıklama ve öneri bağla. Kalıcı bulgu kimliğini merkezi servis versin. test_retry_one_item yalnız hatalı guided/q1 sorusunu hedeflesin ve standard değişmesin. (Yerel adapter testi `test_multiple_refs_find_second_block_error` geçti; merkezi kalıcı bulgu kimliği backend entegrasyonunda bağlanacak.)

### 2 · Yanlış kabulü önle

- [x] Hasan, tests/test_validation.py içinde test_library_mutations ile yukarıdaki beş satırı, ipucu sızıntısını ve farklı bloktan gelen aynı sayıyı denesin. Hesaplanan 13 yeni kaynak iddiası sayılmasın. Değerleri tekrar etmeyen geçerli sorular engellenmesin. (`tests/test_fidelity.py` içinde geçti.)
- [x] backend/quality/numeric_checker.py ve consistency_checker.py içinde kaynakla ilişkili değerleri rolüne göre karşılaştır. Güvenilir işlem kuralı varsa sonucu bağımsız hesapla. Kural yoksa kesin hata ilan etme. Anahtarın soru metniyle birlikte aynı yanlış değere kaymasını da denetle.
- [x] backend/quality/concept_checker.py ve semantic_checker.py için test_guided_keeps_goal ekle. Yalnız listeleme isteyen destekli sürüm, gerekçesiz neden iddiası ve yorum gerektiren rubrik REVIEW üretmeli. Yaratıcı tahmin isteği gerçek iddia sayılmamalı. Ateşman yalnız bilgi amaçlı kalsın. (`tests/test_nlp.py` içinde geçti.)

### 3 · Onay ve baskı

- [x] Hasan ve proje sahibi, backend/output/gate.py ile merkezi exports uçları arasında student_pdf → worksheet eşlemesini doğrulasın. READY öğretmen onayı sayılmasın. tests/test_validation.py içinde test_all_exports_reject_stale her üç türde onaysız, açık bulgulu, sürümü farklı ve üretim sırasında değişen kaydı reddetsin. (Yerel gate testi geçti; merkezi exports uçları henüz mevcut değil.)
- [ ] Proje sahibi, eski sekme ve gecikmiş görev yazımını gerçek veritabanında sınasın. Değişen kopya, kaynak, biçim, ipucu veya soru eski onayı düşürmeli. Sürüm çatışması 409, engelli içerik 422 olmalı. Hasan’ın yerel geri çağrı testi bu kanıtı sağlamaz.
- [x] Hasan, backend/output/pdf_generator.py, worksheet_template.py, board_generator.py ve answer_key.py için tests/test_output.py içinde test_mixed_multipage_batch eklesin. Ortak başlıkla 18 tek sayfalık ve 6 iki sayfalık kopya 30 sayfa etmeli. Sıra, Türkçe glif, cevap alanı, ayrı rubrik, kırpılma ve öğrenci alanlarında anahtar yokluğu denetlensin. Ceyhun tahtayı gerçek ekranda açsın. (PDF ve tahta verisi geçti; Ceyhun canlı ekranı bekliyor.)

### 4 · Teslim kanıtı

- [ ] tests/test_quality_dataset.py ve examples/quality_dataset.json yanında hata türü ve alan bazında rapor üret. (Kırılım raporu eklendi; 18 sentetik kaynak geçti.) Altı dersten üçer kaynak ve ekip dışı öğretmenden iki yeni izinli kaynakla 20 kaynak × 2 sürümü değerlendir. Temiz, bozuk ve öğretmen kararı bekleyenleri ayrı say. Kişisel verileri depoya koyma.
- [ ] İki dersle ilk entegrasyonu yap. Son kabulde üç farklı ders ve önceden seçilmemiş kaynakla düz metinden onaylı çıktıya ulaş. Gerçek cihaz, model, süre, düzeltme ve hata sayılarını kaydet.
- [ ] Hasan’ın 02:10–02:45 demosunda 45 → 54 hatası, engellenen çıktı, düzeltme, yeni onay, öğrenci PDF’si, anahtar ve tahta gösterilsin. İki sürümü fiziksel bas. Mimari s.12’deki beş uçtan uca provanın en az üçünü rehber s.28 ve 33’e göre süreli ekip provası olarak yapmayı öneriyorum.
- [x] Rehber s.35 teslim kaydını geçti, kaldı veya denenmedi olarak doldur. (`docs/hasan-teslim-kaydi.md` oluşturuldu; ekip/fiziksel baskı satırları `denenmedi`.) Onay atlama, cevap veya veri sızıntısı ve yeni ders için kod değiştirme gereksinimi teslimi durdurur.

## Doğrulama ve bağımsız inceleme

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m tests.test_quality_dataset
```

Beklenen sonuç tüm testlerin geçmesi ve hata oranlarının örnek sayılarıyla birlikte gösterilmesi. İncelemede kaynaklar arası karışma, belirsiz sayının kesin hata sayılması, geçerli türetilmiş sonuçların engellenmesi, eski onay ve öğrenciye cevap sızıntısı özellikle kontrol edilmeli. Gerçek backend, model, fiziksel baskı ve öğretmen denemesi ayrıca belgelenmeli.
