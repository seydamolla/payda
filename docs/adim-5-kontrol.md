# PAYDA · 5. adım kontrolü

Ortak planın iki soru sürümü arasında korunmasını denetledik. Backend için test edilen akışlar geçti. Öğretmen incelemesi gereklidir. Sınıf pilotu ve mobil entegrasyon bu kontrolün kapsamı dışındadır.

## Bulgular ve kararlar

| Önem | Önceki davranış | Düzeltilen davranış |
| --- | --- | --- |
| Kritik | Başka bir bloktaki sayı kabul edilebiliyordu. | İki soru aynı sayı kümesini kullanmalı ve sayılar ilgili alıntıda bulunmalı. |
| Kritik | Tek soru yenilenince harici bulgular kaybolabiliyordu. | Diğer bulgular korunuyor. Yenilenen metin tekrar kontrol ediliyor. |
| Kritik | Eski onaydan sonra yeniden denetim atlanabiliyordu. | Onayda, PDF önizleme ve indirmede tekrar denetim var. Çıktı hazırlanırken sürüm değişirse dosya dönmüyor. |
| Kritik | Cevap 8 veya sonuç 8 gibi açık cevaplar geçebiliyordu. | Bazı kısa ve açık cevap kalıpları engelleniyor. |
| Orta | Eşleşme kimlikleri ve soru sayısı eksik olabiliyordu. | Türler, kimlikler, sıra, adet, ortak hedef ve yanıt sınanıyor. |
| Orta | Kilitli sorunun hedefi değiştirilebiliyordu. | Önce kilidin kaldırılması isteniyor. |
| Orta | Konu kayması ve zayıf yönlendirmeler görünmüyordu. | Sözcük tabanlı uyarı için öğretmen kararı gerekiyor. |

## Denemeler

Önceki 42 teste 16 test eklendi. İlk 9 yeni test eski kodda başarısız oldu. Son çalıştırmada 58 test geçti. Test istemcisi için bir httpx kullanım uyarısı kaldı. Tekrar çalıştırmak için depo kökünde sanal ortamı etkinleştirip `python -m pytest -q` kullanın.

Yerel Qwen3 4B Instruct ile geçici veritabanında üç ayrı 5. sınıf denemesi yapıldı. Her birinde soru sayısı birdi. Aşağıdaki süreler tek çalıştırmada ölçülen görev süreleridir. Öğretmen kararları test amacıyla simüle edildi.

| Ders | Kaynak ve amaç | Sonuç |
| --- | --- | --- |
| Matematik | 32 kitabı 4 rafa eşit paylaştırma | 9,2 sn. Yanıt 8. İki sürümde de aynı sayılar kullanıldı. |
| Türkçe | Elif otobüsü kaçırdığı için okula yürüdü. Nedeni belirleme | 8,1 sn. “Nedeni düşünün” uyarısı açıkken onay reddedildi. Ayrı tekrarda öğretmen düzenlemesi ve incelemesiyle çıktı alındı. |
| Sosyal Bilgiler | 1932 yılında kütüphane açıldı. 1935 yılında yeni kitaplar geldi. | 9,7 sn. Modelin işaret ettiği kaynak bloğu üzerinden kural tabanlı biçimlendirme iki olayı ve yılı korudu. |

Her ders için standart ve destekli çalışma kâğıdı, öğretmen anahtarı ve tahta PDF yanıtları indirildi. Bu kontrolde dosya türü ve indirme durumu sınandı. Görsel kalite ve sınıftaki öğrenme etkisi bu ölçümden çıkarılamaz.

## İyileştirme sırası

1. Hasan ile birim, işaret, sayıların hangi nesneye ait olduğu, aritmetik doğruluk ve dolaylı cevap sızıntısı için karşı örnekler hazırlayın. Sayı kümesi eşitliği bunları kanıtlamaz.
2. Talha ile anlamsal hedef uyumunu, yönlendirmelerin yararını ve daha karmaşık kronoloji örneklerini ölçün. Tarih kuralı tek soru ve iki açık tarihli kısa Türkçe cümleyle sınırlıdır.
3. Ceyhun ile uyarıların, iki sürüme yansıyan cevap düzenlemesinin ve gerekli okuma parçalarının öğretmen ekranında ve baskıda görünürlüğünü sınayın. Türkçe örneğinde standart soru kaynak metin olmadan yetersiz kalabilir.
4. Altı ders türü ve 20 kaynaklık kabul setiyle yanlış engelleri ve kaçırılan hataları ayrı raporlayın.
