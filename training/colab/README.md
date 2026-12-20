# PAYDA · Qwen3 8B için matematik eğitimi

[Colab’da aç](https://colab.research.google.com/github/seydamolla/payda/blob/feat/seyda-colab/training/colab/PAYDA_Qwen3_8B.ipynb) · [Defteri indir](./PAYDA_Qwen3_8B.ipynb)

## Talha için hızlı başlangıç

1. GitHub bağlantısı izin isterse GitHub oturumunla defteri indir. [Colab](https://colab.research.google.com/) içinde **Dosya → Not defteri yükle** yoluyla yalnızca `PAYDA_Qwen3_8B.ipynb` dosyasını aç. Defter kendi verisini ve kaynak kodunu içerir. GitHub anahtarı veya Drive izni gerekmez.
2. **Çalışma zamanı → Çalışma zamanı türünü değiştir → GPU** seç. Ücretsiz GPU bulunması veya oturum süresi garanti edilmez. İlk indirme yaklaşık 16,4 GB. [Colab kaynakları](https://research.google.com/colaboratory/faq.html)
3. **pilot** profilinde **Tümünü çalıştır**. 32 eğitim ve 8 doğrulama kaydıyla donanım ve biçim kontrolü yapılır. En uzun eğitim kaydı pilota dahildir.
4. Pilot tamamlanınca profili **tam** yap ve **Tümünü çalıştır**. Yeni adaptör temel modelden başlar. Tam koşu 1.000 eğitim kaydı ve 250 optimizasyon adımı içerir. İlk ölçüm ile eğitim sonrası ölçümün ikisi de aynı 76 kayıtta yapılır.
5. **PAYDA-tam-sonuc.zip** dosyasını oturum kapanmadan indir. Şeyda’ya run.json, base.json, candidate.json ve inceleme.csv dosyalarını ilet. Adaptör ve model ağırlıklarını Git’e ekleme.

**kontrol** profili eğitim yapmadan gömülü kaynakları ve veri tutarlılığını sınar. Tam koşu uzun sürerse kopan Colab oturumunda diskte kalan dosyalar kaybolabilir. Bu sürümde başka oturumda yarıdan devam yoktur.

## Veri kapsamı

| Görev | Kayıt | Beklenen davranış |
|---|---:|---|
| solve | 300 | 64 matematik konusundan sayısal çözüm ve gerekçe |
| repair | 350 | Seçilen şık, doğru şık ve diğer yanlış üzerinden olası hata ve iki soru |
| workshop | 200 | Atölyenin tek yanlış şık onarım isteğinde kanıt ve önceki öneri ile geri bildirim |
| audit | 100 | Önerilen değeri kontrol etme. 50 doğru ve 50 yanlış öneri |
| special | 50 | Eksik veri, çelişki veya tanımsız işlem durumunda cevap uydurmama |

Toplam 737 ayrı soru var. 263 soruda aynı soru için iki ayrı yanlış seçim kasıtlı olarak yer alıyor. Eğitimde gerçek öğrenci kaydı kullanılmadı. İçerik ekip için üretilmiş sentetik örneklerdir ve öğretmen onayı yoktur. Bazı kalıplar sayıları değiştirilerek yeniden kullanılmıştır. Her örneğin öğrencinin gerçek düşüncesini açıkladığı varsayılmaz.

`seed.jsonl` önceki PAYDA matematik paketinden uyarlanan 570 kayıt içerir. `pairs.py` 215 soruda iki farklı yanlış işlemden 430 kayıt üretir. `corpus.py` sayıları, grup ve soru ayrımını, alan türlerini, ipucu biçimini ve şık tekrarını sınar. Bu kontroller bütün matematiksel gerekçeleri otomatik doğrulamaz. `valid.jsonl` Talha'nın ilk denemesindeki 64 çözülebilir soru ve 12 yanılgı kaydıdır. Bunlar geliştirme kümesidir. Doğrulamada eksik veri, öneri denetimi ve atölye düzeltme görevi ayrı ayrı ölçülmez.

`workshop` girdileri cc924d8 sürümündeki backend/tutor.py dosyasının tek yanlış seçeneği düzeltme adımını örnekler. Çıktı alanları ad, note, hint ve follow_up olur. Birden fazla makul açıklama olabilir. İpuçları tanı koymamalı. Defter kaynak belge aramasını, dört aşamalı etkinliğin tamamını veya BGE-M3 modelini eğitmez.

## Model ve ölçüm

[Qwen/Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B/tree/b968826d9c46dd6066d109eabc6255188de91218) sürümü sabitlenmiştir. [PEFT ve bitsandbytes](https://huggingface.co/docs/peft/en/developer_guides/quantization) ile NF4 çift nicemleme kullanılır. Küçük GPU için yalnız q_proj ve v_proj hedeflenir. LoRA r=8, alpha=16, dropout=0,05. Tek tur, öğrenme oranı 0,00008, ilk %5 ısınma, kosinüs azalma, mikro grup 1 ve biriktirme 4. BF16 desteği bulunmayan CUDA cihazlarında FP16 seçilir. 768 token üzerindeki kayıtlar sessizce kırpılmaz. Kayba yalnız asistan yanıtı ve bitiş belirteci katılır.

- **run.json** veri özetleri, GPU, kitaplık sürümleri, kayıp, perplexity, yanıt süresi, sayısal doğruluk ve ipucu biçim sayıları içerir. Temel ölçüm aynı modelde adaptör devre dışıyken alınır. İlk Ollama Q4_K_M raporuyla birebir kıyas yapma. Burada HF NF4, düşünmesiz sohbet şablonu ve serbest JSON üretimi kullanılır.
- **base.json ve candidate.json** aynı girdilerdeki yanıtları içerir. Sadece doğru cevabı saymakla kalma, açıklama ve sonucun uyumunu da incele.
- **inceleme.csv** dosyasının sırası karışıktır. Öğretmen notu seçimi açıklamıyorsa 0, genel kalıyorsa 1, seçime ulaştıran olası bir işlemi açıklıyorsa 2 ver. Öğrenci soruları uygun ve cevabı sızdırmıyorsa sonraki sütuna 1 ver. Sonra inceleme_esleme.json üzerinden koşulları karşılaştır.
- **eligible_for_review** tam koşuda kayıp düşer, sayısal başarı ve biçim geçişleri gerilemezse true olur. Bu bir yayın kararı değildir. 12 ipucu örneği dört gruptan geldiği için yeni konularda ayrıca inceleme gerekir.
- **adapter/** PEFT adaptörü ve belirteçleyiciyi içerir. Temel model ağırlıkları ZIP’e eklenmez.

## İsteğe bağlı GGUF ve Ollama

Tam koşudan sonra önce ZIP'i indir. Ardından inceleme başarılıysa son hücrede GGUF_HAZIRLA değerini True yapıp yalnız o hücreyi çalıştır. Temel model önbellekteyken yaklaşık 45 GiB ek disk ayır. `export_gguf.py` sabit sürümdeki orijinal ağırlıklarla adaptörü parça parça birleştirir ve [llama.cpp](https://github.com/ggml-org/llama.cpp/tree/3e09b6332076c062356d4fd3201247cb2d2b8d7d) ile Q4_K_M çıktısı üretir. Dönüşüm için CPU, ağ ve derleme araçları gerekir. Dosya Colab Dosyalar panelinden indirilir.

Yerelde GGUF dosyasının yanına Modelfile adında tek satırlık bir dosya oluştur.

~~~text
FROM ./payda-Q4_K_M.gguf
~~~

[Ollama içe aktarma](https://docs.ollama.com/import) için önce ollama list ile kullanılmayan bir aday etiketi seç.

~~~sh
ollama create qwen3:payda-mat-v1 -f Modelfile
ollama run qwen3:payda-mat-v1
~~~

Temel etiketi koru. Yeni GGUF’yi Ceyhun’un bağımsız test paketiyle aynı Ollama ayarlarında tekrar ölç. Ayrı yanılgı testlerini ve öğretmen değerlendirmesini de yap. Adayı yalnız izole bir PAYDA denemesinde PAYDA_MODEL değişkeni ile seç. Bu değişiklik sunucuyu, varsayılan modeli veya main dalını güncellemez.

## Kaynak kod ve test

Bu dizinde çalıştır. İlk üç komut standart Python ile çalışır.

~~~sh
python corpus.py
python build_notebook.py
python -m unittest test_colab -v
~~~

CUDA uyumlu PyTorch ve requirements-colab.txt kurulu ayrı bir ortamda aşağıdaki komutlar kullanılabilir. Çıktılar için her defasında yeni klasör seç.

~~~sh
python train.py --tokens
python train.py --tiny --out runs/cpu-deneme
python train.py --pilot --out runs/pilot
python train.py --out runs/full
python export_gguf.py runs/full gguf
~~~

--tiny rastgele küçük Qwen3 ile CPU üzerinde maskeleme, eğitim ve kayıt akışını sınar. Bu çıktıyla model kalitesi karşılaştırması yapılmaz. Yerel belirteçleyici için --tokenizer yol seçeneğini kullan. Kaynaklar güncellendiğinde build_notebook.py ile defteri yeniden üret.
