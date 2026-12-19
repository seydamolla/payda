# PAYDA · Graphify incelemesi

[PR #4](https://github.com/seydamolla/payda/pull/4) üzerinde görünen 11 madde incelendi. Giriş isteyen iki P3 uyarısının içeriği doğrulanamadı.

| No | Bulgu | Karar ve kontrol |
|---|---|---|
| 1 | Boş paragraf uzun kaynakta üretimi durduruyor | Boş bloklar eleniyor. Kalan blokların kimlikleri korunuyor. Tamamen boş kaynak reddediliyor. |
| 2 | Bağlam sınırında biten geçerli yanıt kesilmiş sayılıyor | Sınırda normal bitiş kabul ediliyor. Açık kesilme sinyali, uzunluk nedeniyle durma ve sınır aşımı reddediliyor. |
| 3 | Geçersiz model yanıtı hata nesnesinde taşınıyor | Ham içerik hatadan çıkarıldı. Yalnızca hatalı alanı yeniden üreten akış korundu. Gerçek bir veri sızıntısı tespit edilmedi. |
| 4 | Alıntı kelime ortasından kesiliyor | En fazla 280 karakterlik kesintisiz alıntı tam kelimelerden seçiliyor. |
| 5 | Salt sayısal işlem kaynak kanıtı sayılmıyor | Basit dört işlemde sıralı sayılar, işlem, kaynak sonucu ve hesaplanan cevap eşleşmeli. Sadece ortak sayılar yetmiyor. |
| 6 | 6000 karakteri aşan kaynak reddediliyor | İstem sınırı korundu. Kavram çıkarma da uzun kaynakta ilgili blokları seçiyor. Bu yol yerel gömme modeli gerektiriyor. |
| 7 | JSON şeması istemde eksik | Değişiklik gerekmedi. Ollama isteğinin format alanında şema zaten gönderiliyor. Test bunu doğruluyor. |
| 8 | Qwen3 yokken Llama 3.2 öncelikli | Mevcut seçim politikası korundu. Otomatik sıra ve PAYDA_MODEL ile açık seçim test edildi. |
| 9 | 181–200 karakterlik hedef taslakta reddediliyor | Ders, API sözleşmesi ve öğretmen ekranı 200 karakter sınırına getirildi. 201 karakter reddediliyor. |
| 10 | Tekrarlı alıntı ilk bloğa bağlanıyor | Önce blok kimliği, ardından benzersiz tam eşleşme ve benzersiz kısmi eşleşme aranıyor. Belirsiz kaynak reddediliyor. |
| 11 | Qwen3 ad varyantlarında düşünme ayarı atlanıyor | Büyük küçük harf farkları, ad alanları ve alternatif model adları hesaba katılıyor. |

Regresyon testleri için `python -m pytest -q tests/test_graphify_review.py tests/test_final_generation.py` çalıştırılabilir.
