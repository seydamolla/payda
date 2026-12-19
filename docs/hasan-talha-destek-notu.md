# Hasan → Talha · Destek Metinleri ve `tutor.py` Değerlendirme Notu

Tarih: 19 Aralık 2026 · Dal: `feat/diagnostics` · Kapsam: `backend/tutor.py` *(dosya değiştirilmedi; bulgular Talha'nın `feat/tutor` dalında değerlendirilmek üzere paylaşıldı)*.

---

## 1. Hazır yüzde örneği (`tutor.example()`) destek metinleri değerlendirmesi

| Alan | Metin | Ölçüt | Değerlendirme |
|---|---|---|---|
| `foundation` | *"Yüzde, yüz eş parçadan kaçını aldığını gösterir. %20 beşte birdir. Önce verilen tutarı beşe böl. Zamda bu payı ekle, indirimde çıkar."* | Kavramı kısa açıklar mı? | **Evet.** Yüzde tanımını ve `%20 = 1/5` ilişkisini sade anlatıyor. |
| `foundation` | *(21 sözcük)* | Son sorunun (`198 TL`) cevabını veriyor mu? | **Hayır.** `198` veya `198 TL` geçmiyor. |
| `strategy` | *"İkinci işlemde başlangıç tutarını kullanma. Her adımın sonunda yeni tutarı yaz. Bir sonraki yüzdeyi bu yeni tutardan hesapla."* | Hangi adımın **neden** değiştiğini anlatıyor mu? | **Kısmen.** Hangi adımın değiştiğini net söylüyor; ancak **"neden"** kısmı örtük. İsteğe bağlı iyileştirme önerisi: *"İkinci yüzde zamlı/indirimli yeni tutara uygulandığı için başlangıç tutarını kullanma..."* |
| `strategy` | *(17 sözcük)* | Son sorunun (`198 TL`) cevabını veriyor mu? | **Hayır.** `198` veya `198 TL` geçmiyor. |

**Küçük tutarlılık notu:** Sistem isteminde `"Her alan kısa olsun, en fazla 15 sözcük"` deniyor; hazır örnekte `foundation` **21**, `strategy` **17** sözcük. Okunabilirlik iyi, ancak canlı model çıktılarında tutarlılık için kuralı 20–25 sözcüğe çekmek veya hazır örneği kısaltmak değerlendirilebilir.

---

## 2. `check_lesson()` ve `Lesson` içinde tespit edilen 4 sızıntı / doğrulama açığı

Aşağıdaki örnekler şu an `backend/tutor.py::check_lesson()` kontrolünden **hata vermeden geçmektedir**:

### 2.1. Birimsiz sayısal cevap sızıntısı (`backend/tutor.py:161-167`)
- **Durum:** `key = lesson.transfer.correct.casefold().strip(". ")` tam metin eşleşmesi arıyor.
- **Tekrarlanabilir örnek:**
  - `transfer.correct = "198 TL"`
  - `strategy = "İkinci işlemde yeni tutarı kullan; örnek olarak 198 bulunur."`
  - `"198 tl"` stringi `"198"` içinde geçmediği için `check_lesson` **geçer**.
- **Öneri:** `backend/quality/numeric_checker.py` içindeki sayı/birim çıkarımını veya kelime sınırlarıyla çekirdek sayı kontrolünü ekle.

### 2.2. 3 karakterden kısa cevap sızıntısı (`backend/tutor.py:162`)
- **Durum:** `if len(key) >= 3` koşulu 1–2 karakterli yanıtları tamamen atlıyor.
- **Tekrarlanabilir örnek:**
  - `transfer.correct = "24"` (ör. `len("24") == 2`)
  - `foundation = "Bu işlemde sonuç 24 çıkar."`
  - Kontrol atlandığı için `check_lesson` **geçer**.
- **Öneri:** `len(key) >= 1` ve `re.search(r"(?<!\w)" + re.escape(key) + r"(?!\w)", text)` ile kelime sınırı kontrolü kullan.

### 2.3. `initial.explanation` ve `probe.explanation` içinde son soru cevabı sızıntısı (`backend/tutor.py:162-167`)
- **Durum:** `key in text` kontrolü yalnızca `(lesson.foundation, lesson.strategy)` üzerinde çalışıyor.
- **Sorun:** `backend/learning.py:127-130` öğrenci `transfer` sorusuna geçmeden hemen önce `initial.explanation` ve `probe.explanation` metinlerini ekranda gösteriyor.
- **Tekrarlanabilir örnek:**
  - `transfer.correct = "198 TL"`
  - `initial.explanation = "Zam sonrası 120 TL olur. Benzer soruda 198 TL bulunur."`
  - `check_lesson` **geçer**, öğrenci son sorunun cevabını önceden görür.
- **Öneri:** `key` kontrol listesine `lesson.initial.explanation` ve `lesson.probe.explanation` alanlarını da ekle.

### 2.4. Aynı destek metni veya `initial.correct == transfer.correct` (`backend/tutor.py:148-160`)
- **Durum:** `len({q.correct.casefold() ...}) == 1` yalnızca **üç sorunun tamamı** aynıysa hata veriyor; sistem istemi ise `"Üç doğru cevap birbirinden farklı olmalı"` diyor. Ayrıca `foundation == strategy` kontrolü yok.
- **Tekrarlanabilir örnek:**
  - `initial.correct = "96 TL"`, `probe.correct = "30 TL"`, `transfer.correct = "96 TL"` → `check_lesson` **geçer** (`len == 2`).
  - `foundation == strategy` → iki yol öğrenciye birebir aynı metni gösterir.
- **Öneri:** `len({...}) != 3` kontrolü ve `foundation.strip().casefold() == strategy.strip().casefold()` engeli ekle.

---

## 3. Sunum / kalite notu (İsteğe bağlı)

`tutor.example()` içindeki destekler klinik/tanılayıcı bir etiket (`kolay`, `BEP`, `tanı`, `disleksi`, `kesin eksiklik`) içermemektedir. Canlı model promptunda da *"Desteği kesin tanı olarak değil, o anki cevaba dayalı çalışma önerisi olarak yaz"* uyarısının korunması önerilir.
