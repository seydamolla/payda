# PAYDA · Doğrulama ve çıktı v1

Python 3.12 ile proje kökünde çalıştırın. Windows üzerinde Arial, Linux üzerinde DejaVu Sans normal ve kalın yazı tipleri gerekir. Eksik glif veya sığmayan soru için üretim durur.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-quality-test.txt
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m tests.test_quality_dataset
```

## Talha ve merkezi backend

[Örnek veri](../examples/quality_v1.json) iki parçadan oluşur. Talha sadece [activity](../contracts/activity.v1.schema.json) üretir. Backend, öğretmenin doğruladığı [context](../contracts/context.v1.schema.json) verisini ayrı sağlar. Kimlikler kaynak ve soru ailelerini bağlar. Açık uçlu soruda kind alanını open yapın ve answers içinde ilgili kimliğe değerlendirme ölçütünü yazın. protected için mümkünse birimle birlikte tam değeri girin. Her varyantı ayrı doğrulayın.

```python
import json
from pathlib import Path
from backend.quality.validator import validate

sample = json.loads(Path("examples/quality_v1.json").read_text(encoding="utf8"))
report = validate(**sample)
print(report.to_dict())
```

BLOCKED düzeltme gerektirir. Talha'ya report.feedback() ile ilgili kaynağı yerel olarak iletin. Tekrar sayısını merkezi servis sınırlar. REVIEW öğretmenin gerekçeli incelemesini bekler. READY bulgu olmadığı anlamına gelir. Hiçbiri onay vermez. Bulgular öğretmen verisi içerir, tahta istemcisine göndermeyin.

## Sürüme bağlı çıktı

Tek giriş noktası backend.output.gate.export fonksiyonudur. Alt PDF fonksiyonları yetki denetimi yapmaz. Backend önce kullanıcı, proje ve özellikle öğretmen anahtarı için erişim yetkisini denetlemelidir.

- Onay sırasında sıralı planı [(activity_dict, context_dict, kopya_sayısı), ...] biçiminde kurun. Aynı soru kimliklerini aynı sırada kullanın. Toplam sınır bu sürümde 30 kopyadır.
- Her varyantın incelemesi bittikten sonra fingerprint(plan) değerini öğretmen onayı ve sürümle aynı işlemde kaydedin. İstemciden onay veya özet kabul etmeyin.
- export("worksheet", plan, requested=revision, read_state=read_state) tek PDF bayt dizisi döndürür. board türü her varyant için düz metin içeren sözlük, teacher_key her varyant için ayrı PDF listesi verir. Tahtada metni HTML olarak çalıştırmayın.
- read_state() her çağrıda veritabanından aynı projeye ait (güncel_sürüm, onaylanan_sürüm, kayıtlı_özet, açık_bulgu_sayısı) döndürür. Üretimden önce ve sonra çağrılır. PermissionError durumunda dosyayı dağıtmayın. Kaynak, hedef, biçim veya plan değişince yeni sürüm açın.

## Kapsam

Türkçe anlam ve hedef kuralları sezgiseldir. Görsel ve dil desteği öğretmen incelemesine bırakılır. Kısa cümle eşiği 12 sözcüktür. Ateşman yalnız uygun Türkçe düz yazıda en az 10 sözcükle gösterilir. Aritmetik kontrolü basit ikili işlemler, belirli birim dönüşümleri ve indirim kalıplarıyla sınırlıdır. Serbest metinde ipucu ve cevap sızıntısının tüm biçimleri otomatik yakalanamaz.

Sentetik test 18 kaynağın ikişer sunumunu ve kontrollü bozulmalarını karşılaştırır. Yanlış engelleme temiz veride BLOCKED oranıdır. Kaçırma, bozulma sonrası yeni bulgu oluşmamasıdır. Bağımsız öğretmen kaynakları ve gerçek model çıktıları ayrıca değerlendirilmelidir.
