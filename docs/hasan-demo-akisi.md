# PAYDA · Canlı Demo Öğrenci Akışı ve Beklenen Sonuçlar (`8-A`)

Tarih: 19 Aralık 2026 · Dal: `feat/diagnostics` · Hazırlayan: Hasan

> **Sunum notu:** Tüm destek yönlendirmeleri kesin bir tanı veya kalıcı öğrenci profili değildir; öğrencinin **o andaki cevabı ve güven seçimine dayalı** geçici çalışma önerisidir.

---

## 1. Ana demo senaryosu — Aynı yanlış cevaptan iki farklı destek

Hazır örnek (`GET /api/v1/learn/example` → **Ardışık yüzde değişimleri**) ile **8-A** sınıfı yayımlanır. İki ayrı öğrenci oturumu (iki ayrı sekme veya telefon) aynı sınıf koduyla katılır.

| Adım | Öğrenci 1 (**Yöntem desteği**) | Öğrenci 2 (**Temel bilgi desteği**) |
|---|---|---|
| **İlk soru** (`100 TL` ürün, önce `%20` zam, sonra `%20` indirim) | **`100 TL`** + **`Eminim`** (`sure`) | **`100 TL`** + **`Eminim`** (`sure`) |
| **Beklenen geçiş** | `probe` (`Ön bilgi kontrolü`) | `probe` (`Ön bilgi kontrolü`) |
| **Takip sorusu** (`40 TL` ürüne önce `%50` zam, sonra yeni fiyat üzerinden `%50` indirim) | **`30 TL`** + **`Eminim`** (`sure`) | **`15 TL`** + **`Eminim`** (`sure`) |
| **Yönlendirilen yol (`route`)** | **`strategy`** (**Yöntem desteği**) | **`foundation`** (**Temel bilgi desteği**) |
| **Gösterilen destek özeti** | Başlangıç tutarını kullanma; her adımdan sonra yeni tutarı yazıp sonraki yüzdeyi ondan hesapla. | Yüzde tanımı ve `%20 = 1/5`; önce beşe böl, zamda ekle, indirimde çıkar. |
| **Yeni örnek (`transfer`)** (`200 TL` çanta, önce `%10` zam, sonra `%10` indirim) | **`198 TL`** + **`Eminim`** | **`198 TL`** + **`Eminim`** *(veya yanlış akışı göstermek için **`200 TL`**)* |
| **Bitiş (`done`) önerisi** | *"Pekiştirmek için yarın benzer bir soru çöz."* | Doğruysa: *"Pekiştirmek için yarın benzer bir soru çöz."* · Yanlışsa: *"Başka bir örnekte tekrar dene."* |

### İki öğrenci tamamladığında öğretmen raporu (`GET /api/v1/learn/rooms/{code}`)

| Rapor alanı | İkisi de son soruyu doğru yaparsa | Öğrenci 2 son soruyu yanlış (`200 TL`) yaparsa |
|---|---:|---:|
| `started` | `2` | `2` |
| `completed` | `2` | `2` |
| `initial` | `0` | `0` |
| `transfer` | `2` | `1` |
| `confident_errors` | `2` | `2` |
| `routes` | `{"strategy": 1, "foundation": 1}` | `{"strategy": 1, "foundation": 1}` |

*(Öğrenci 1 bitirip Öğrenci 2 henüz bitirmediğinde: `started: 2`, `completed: 1`, `routes: {"strategy": 1}` görünür.)*

---

## 2. Sınır durumları (soru-cevap veya yedek prova için)

| Yol | İlk soru cevabı | Güven seçimi | Takip sorusunu görür mü? | Yönlendirme (`route`) | Destek kutusu |
|---|---|---|---|---|---|
| **Doğrudan uygulama** | **`96 TL`** (Doğru) | **`Eminim`** (`sure`) | **Hayır** — doğrudan `transfer` sorusuna geçer | `direct` | Gösterilmez |
| **Düşük güvenle doğru** | **`96 TL`** (Doğru) | **`Kararsızım`** (`unsure`) veya **`Tahmin ettim`** (`guess`) | **Evet** — `probe` sorusunu görür | `probe` doğru → `strategy` · `probe` yanlış → `foundation` | İlgili destek gösterilir |

---

## 3. Jüri karşısında söylenecek tek cümle

> *"Aynı yanlış cevabı veren iki öğrenciyi aynı anlatıma göndermiyoruz; takip sorusundaki cevaplarına göre birine **yöntem**, diğerine **temel bilgi** desteği öneriyoruz. Bu kesin bir teşhis değil, öğrencinin o andaki yanıtına dayalı bir çalışma önerisidir ve öğretmen bir sonraki dersi sınıf raporuna bakarak planlar."*

---

## 4. Hızlı doğrulama komutu

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_workshop.py
```
