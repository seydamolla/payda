# Canlı taslakta ilgisiz temel destek cümlesi

**Etki.** Taslak üretildi, yayımlandı ve öğrenci akışı tamamlandı. Temel bilgi desteğinde öğrenciye yararı olmayan bir cümle yer aldı. Bu metin öğretmen önizlemesinde ayıklanabilir.

**Tekrar adımları.** Ollama üzerinde `qwen3:4b-instruct` ile çalışan atölyenin `POST /api/v1/learn/draft` ucuna aşağıdaki gövdeyi gönderin. Sonra `foundation` metnini inceleyin. Model denemeden denemeye farklı metin üretebilir.

```json
{
  "source": "Bir sayinin yarisi 2'ye, ceyregi 4'e bolunerek bulunur. 36'nin yarisi 18, ceyregi 9'dur. Orneklerde pozitif tam sayilar kullanilir.",
  "goal": "Bir doğal sayının yarısını ve çeyreğini bulma"
}
```

**Beklenen.** Destek, yarıyı bulmak için ikiye ve çeyreği bulmak için dörde bölme kuralını kısa ve anlaşılır biçimde açıklıyor.

**Gözlenen.** HTTP 200. Yanıttaki temel destek metni şu şekildeydi. “Sayıyı ikiye böl. Sonra döner.” Aynı taslağın yöntem desteği “Yarısı için 2'ye, çeyreği için 4'e böl.” şeklindeydi.

**İncelenecek yer.** `backend/tutor.py` içinde model çağrısı ve sistem istemi, 117–127. satırlar. Sınıf verisi ve rapor doğru kaldı.

**Öneri.** Temel destek için isteme bağlamla ilişkili tek uygulanabilir işlem ve kısa bir gerekçe isteği ekleyin. Düzeltmeyi sayısal ve sözel kaynaklarla tekrarlayın. Öğretmen önizlemesinde destek metninin elle düzenlenmesini kullanın.
