# Öğretmen Doğrulama Testi · Yanılgı Etiketleri ve Okuma Desteği

Tarih: 19 Aralık 2026 · Dal: `feat/diagnostics`

> [!IMPORTANT]
> **Durum: Gerçek öğretmen / öğrenci verisi henüz toplanmadı (`0 / 15–20` cevap).**
> Hiçbir sayı, öğrenci yanıtı veya öğretmen yorumu **uydurulmamıştır**. Bu dosya, öğretmenden adsız sınıf yanıtları geldiğinde doldurulmaya hazır şablondur.

---

## 1. Öğretmene verilecek sorular (yüzde örneği)

1. **İlk soru (`initial`):** 100 TL’lik bir ürün önce %20 zamlanıyor, sonra yeni fiyatı üzerinden %20 indirime giriyor. Son fiyat kaç TL?
   - Şıklar: `96 TL` (doğru), `100 TL` (**Y1**), `80 TL` (**Y2**)
2. **Sade ikiz (`plain`):** 100 TL. Önce %20 zam. Yeni fiyata %20 indirim. Son fiyat kaç TL?
   - Şıklar: `96 TL` (doğru), `100 TL` (**Y1**), `80 TL` (**Y2**)
3. **Takip sorusu (`probe`):** 40 TL’lik bir ürün önce %50 zamlanıyor. Yeni fiyat üzerinden %50 indirim yapılırsa son fiyat kaç TL olur?
   - Şıklar: `30 TL` (doğru), `20 TL` (**Y2**), `15 TL` (**Y3**)
4. **Yeni örnek (`transfer`):** 200 TL’lik bir çanta önce %10 zamlanıyor. Ardından yeni fiyatı üzerinden %10 indirim uygulanıyor. Kaç TL ödenir?
   - Şıklar: `198 TL` (doğru), `200 TL` (**Y1**), `180 TL` (**Y2**)

## 2. Etiket sözlüğü (öğretmene gösterilecek)

- **Y1:** Zam ve indirim aynı oranda olduğu için birbirini götürüyor sanıyor. *(Destek: yöntem)*
- **Y2:** Zam adımını atlayıp yalnızca indirimi uyguluyor. *(Destek: temel bilgi)*
- **Y3:** Yeni fiyatta indirim adımını iki kez uygulayıp yarısının yarısını alıyor. *(Destek: temel bilgi)*

---

## 3. Adsız öğrenci cevapları kayıt tablosu (doldurulacak)

*Öğrenci adı, numarası veya sınıf dışı kişisel bilgi yazılmaz. Her yanlış cevap için öğretmene "Bu hata hangi etiket?" sorusu sorulur.*

| # | Soru (`initial` / `plain` / `probe` / `transfer`) | Seçilen şık | Sistem etiketi | Öğretmen etiketi | Eşleşti mi? (`Evet` / `Hayır`) |
|---:|---|---|---|---|---|
| 1 | — | — | — | — | — |
| 2 | — | — | — | — | — |
| 3 | — | — | — | — | — |
| 4 | — | — | — | — | — |
| 5 | — | — | — | — | — |
| 6 | — | — | — | — | — |
| 7 | — | — | — | — | — |
| 8 | — | — | — | — | — |
| 9 | — | — | — | — | — |
| 10 | — | — | — | — | — |
| 11 | — | — | — | — | — |
| 12 | — | — | — | — | — |
| 13 | — | — | — | — | — |
| 14 | — | — | — | — | — |
| 15 | — | — | — | — | — |
| 16 | — | — | — | — | — |
| 17 | — | — | — | — | — |
| 18 | — | — | — | — | — |
| 19 | — | — | — | — | — |
| 20 | — | — | — | — | — |

## 4. Özet ve okuma güçlüğü sorusu (henüz doldurulmadı)

- **Toplanan adsız yanlış cevap sayısı:** `0` *(henüz toplanmadı)*
- **Öğretmenin doğru bulduğu etiket sayısı:** `—` *(henüz ölçülmedi)*
- **Etiket uyum oranı:** `—` *(henüz ölçülmedi)*
- **Soruyu okuyamayan / uzun metinde takılan öğrenci örneği var mı?** *Henüz öğretmene sorulmadı.*
- **Öğretmenin önerdiği yeni etiket veya not:** *Henüz alınmadı.*

---

## 5. Sentetik Sınıf Simülasyonu (Yalnızca Sistem ve Rapor Testi)

> [!NOTE]
> Bu bölüm **yalnızca sentetik sistem/rapor testidir**; gerçek öğretmen veya öğrenci verisi **değildir** ve Bölüm 3–4'teki gerçek öğretmen doğrulamasının yerine geçmez.
>
> **Yapay zekâ modelinin kafasını karıştırmaz:** `scripts/simulate_synthetic_class.py` Ollama veya herhangi bir LLM'i **hiç çağırmaz**, model eğitimi yapmaz ve varsayılan olarak geçici SQLite veritabanında yalıtılmış şekilde çalışır. `backend/learning.py` kararları kural tabanlıdır ve oturum bitince soru/cevap metni silinir (`scrubbed_states_valid = True`).

### Çalıştırma komutları

```powershell
# Yeni rastgele 20 sentetik öğrenciyle rapor üret
python scripts/simulate_synthetic_class.py

# Tekrarlanabilir tohum (seed) ile 20 sentetik öğrenci
python scripts/simulate_synthetic_class.py --seed 42 --students 20

# Yerelde çalışan prova sunucusuna sentetik sınıf ekle (yalnızca 127.0.0.1 / localhost)
python scripts/simulate_synthetic_class.py --base-url http://127.0.0.1:8231
```

### Kayıtlı örnek koşu (`--seed 42 --students 20`, **sentetik**)

- **Başlayan / tamamlanan oturum (`started` / `completed`):** `20` / `20`
- **İlk soru doğru (`initial`) / yeni soru doğru (`transfer`) / emin yanlış (`confident_errors`):** `3` / `17` / `5`
- **Destek yolları (`routes`):** `{"direct": 2, "foundation": 6, "reading": 7, "strategy": 5}`
- **İlk soru etiketli yanlışlar (`wrong_choices`):** `Y1: 10`, `Y2: 7` *(takip sorusunda `Y3` 3 oturumda görüldü)*
- **Sesli dinleme (`listened`):** `17`
- **Oturum sonu veri temizliği (`scrubbed_states_valid`):** `True` *(yalnızca `step`, `scores`, `route`, `confidence`, `tags`, `listened` saklandı)*
