"""Defteri çevrimdışı oluşturur. Yalnız JSONL verileri sıkıştırılır, kaynak kod görünür."""

import base64
import gzip
import hashlib
import json
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = "PAYDA_Qwen3_8B.ipynb"


def notebook():
    cells = []

    def cell(text, kind="code", hidden=False):
        lines = text.strip().splitlines(keepends=True)
        obj = {"cell_type": kind, "source": lines, "metadata": {"id": f"payda_{len(cells):02}"}}
        if kind == "code":
            obj.update(outputs=[], execution_count=None)
            if hidden:
                obj["metadata"]["cellView"] = "form"
        cells.append(obj)

    def md(s):
        cell(s, "markdown")

    md("""# PAYDA · Qwen3 8B matematik eğitimi
**Talha için** · Türkçe matematik, seçilen yanlış şık ve öğrenciye ipucu

1. **Çalışma zamanı → Çalışma zamanı türünü değiştir → GPU** seç. İlk çalışmada ücretsiz bir GPU kullanabilirsin. GPU bulunması ve süresi garanti edilmez.
2. Aşağıdaki profil alanında **pilot** ile 32 eğitim kaydını dene. Sonra **tam** seçip yeniden **Tümünü çalıştır**. Zaman kısıtlıysa doğrudan tam koşuyu başlatabilirsin.
3. Çıktı ZIP’ini oturum kapanmadan indir. Tam koşu tek başına 1.000 kayıtla sıfırdan yeni bir adaptör eğitir. Önceki pilotun ağırlıklarını kullanmaz.

Defter veriyi ve kodu içerir. GitHub anahtarı, Drive izni veya dosya yüklemesi gerekmez. İlk model indirmesi yaklaşık 16,4 GB. Temel model Qwen/Qwen3-8B, yöntem 4 bit NF4 QLoRA. Ceyhun’un sınavı ve gerçek öğrenci kayıtları bu defterde yok.""")
    cell("""#@title 1 · Çalışma profilini seç
PROFIL = "pilot" #@param ["pilot", "tam", "kontrol"]
GGUF_HAZIRLA = False #@param {type:"boolean"}
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

assert PROFIL in ("pilot","tam","kontrol")
ROOT=Path("/content") if Path("/content").is_dir() else Path.cwd()
WORK=Path(tempfile.mkdtemp(prefix="payda_",dir=ROOT))
os.chdir(WORK)
os.environ.update(HF_HUB_DISABLE_TELEMETRY="1",TOKENIZERS_PARALLELISM="false",WANDB_DISABLED="true")
def run(*args):
    subprocess.run(list(map(str,args)),check=True,cwd=WORK)
if PROFIL!="kontrol":
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("Önce çalışma zamanı türünden GPU seç. Yalnız dosya kontrolü için kontrol profilini kullan.")
    print("GPU", torch.cuda.get_device_name(), "BF16" if torch.cuda.is_bf16_supported() else "FP16")
    print("Boş GPU belleği (GiB)",round(torch.cuda.mem_get_info()[0]/2**30,1))
    print("Boş disk (GiB)",round(shutil.disk_usage(WORK).free/2**30,1))
print("Çalışma klasörü",WORK)""")
    md("""## 2 · Veriyi ve kodu hazırla
İlk hücre iki sıkıştırılmış JSONL dosyasını açar ve sağlama toplamlarını karşılaştırır. Alttaki hücrelerde denetlenebilir Python kaynakları yer alır. **kontrol** profilinde model indirilmez.""")
    code = ["#@title Verileri doğrula ve aç", "import gzip", "import hashlib", "from base64 import b64decode", ""]
    for name in ("seed.jsonl", "valid.jsonl"):
        raw = (HERE / name).read_text(encoding="utf8").encode("utf8")
        payload = bytearray(gzip.compress(raw, compresslevel=9, mtime=0))
        payload[9] = 255  # Platformdan bağımsız gzip başlığı
        blob = base64.b64encode(payload).decode()
        code += [
            "payload = (",
            *["    " + repr(s) for s in textwrap.wrap(blob, 116)],
            ")",
            "raw = gzip.decompress(b64decode(payload, validate=True))",
            f'if hashlib.sha256(raw).hexdigest() != "{hashlib.sha256(raw).hexdigest()}": raise ValueError("Veri doğrulanamadı")',
            f'(WORK / "{name}").write_bytes(raw)',
        ]
    cell("\n".join(code), hidden=True)
    for name in ("requirements-colab.txt", "pairs.py", "corpus.py", "train.py", "export_gguf.py"):
        cell("%%writefile " + name + "\n" + (HERE / name).read_text("utf8"))
    cell("""#@title 3 · Kayıt sayısı, seçenekler, biçim ve eğitim ayrımı
run(sys.executable,"-B","corpus.py")""")
    md("""## 4 · Eğitim ortamı
GPU profilleri Colab’ın mevcut CUDA ve PyTorch kurulumunu kullanan ayrı bir Python ortamı oluşturur. Temel ağırlıklar sabit kalır. Sadece dikkat katmanlarındaki Q ve V izdüşümlerine eklenen LoRA parametreleri eğitilir. BF16 desteği yoksa FP16 kullanılır.""")
    cell("""#@title CUDA ortamını ve sürümleri kontrol et
if PROFIL!="kontrol":
    import venv
    env=ROOT/"payda_qwen3_env_v1"
    venv.EnvBuilder(system_site_packages=True, symlinks=True, with_pip=False).create(env)
    PY=env/"bin"/"python"
    run(PY,"-m","pip","install","--disable-pip-version-check","--quiet","-r","requirements-colab.txt")
    run(PY,"-c","import torch,bitsandbytes,transformers,peft; assert torch.cuda.is_available(); print(torch.__version__,transformers.__version__,peft.__version__,bitsandbytes.__version__)")
    run(PY,"-u","train.py","--tokens")""")
    md("""## 5 · Temel ölçüm → eğitim → aday ölçümü
Her iki ölçüm aynı temel ağırlıklarla çalışır. Tam koşuda 64 matematik cevabı ve 12 ipucu önce ve sonra üretilir. Ollama Q4_K_M ile bu defterin NF4 değerleri farklı koşullarda elde edilir. Eğitimin etkisini bu defterdeki iki sütunla karşılaştır.""")
    cell("""#@title Eğitimi çalıştır
if PROFIL!="kontrol":
    RUN=WORK/PROFIL
    opts=["--pilot"] if PROFIL=="pilot" else []
    run(PY,"-B","-u","train.py","--out",RUN,*opts)
    result=json.loads((RUN/"run.json").read_text("utf8"))
    print("Ölçüt                    Temel        Aday")
    for key in ("math_strict","math_value","hint_format","loss","perplexity","median_seconds","p95_seconds"):
        print(f"{key:22} {result['base'][key]:11.4f} {result['candidate'][key]:11.4f}")
    print("Adım",result["steps"],"• GPU tepe GiB",result["peak_gpu_gib"])
    print("İnceleme eşiği geçti mi?",result["eligible_for_review"])
else:
    print("Kontrol tamamlandı. Eğitim için pilot veya tam profilini seç.")""")
    md("""## 6 · Adaptörü ve raporları indir
ZIP dosyasını sakla. **İçerik kontrolü** için önce inceleme.csv dosyasını puanla. Seçilen cevabı açıklamıyorsa 0, genel bir yorumsa 1, o cevabı gerçekten açıklıyorsa 2 yaz. İpuçları doğrudan öğrenciye yöneliyor ve sonucu vermiyorsa ikinci sütuna 1, aksi halde 0 yaz. Eşleştirme için daha sonra inceleme_esleme.json dosyasına bak. Biçim puanı içerik doğruluğunu ölçmez.""")
    cell("""#@title Sonuçları paketle
if PROFIL!="kontrol":
    package=WORK/f"PAYDA-{PROFIL}-sonuc.zip"
    with zipfile.ZipFile(package,"w",zipfile.ZIP_DEFLATED) as z:
        for f in sorted(RUN.rglob("*")):
            if f.is_file() and "checkpoints" not in f.relative_to(RUN).parts:
                z.write(f,f.relative_to(RUN).as_posix())
    with zipfile.ZipFile(package) as z:
        assert z.testzip() is None and "adapter/adapter_model.safetensors" in z.namelist()
    print("Sonuç dosyası",package)
    from google.colab import files
    files.download(str(package))""")
    md("""## 7 · İsteğe bağlı Ollama adayı
Önce adaptörü indir. Tam koşunun raporunu incele. Dönüştürme isteniyorsa **yalnız aşağıdaki hücrede** GGUF_HAZIRLA değerini True yapıp bu hücreyi çalıştır. Kaynak model hâlâ önbellekte olmalı. Yaklaşık 45 GiB ek boş disk ve CPU derlemesi gerekir. Çıktı yeni bir yerel etikette denenir. Çalışan PAYDA modeline otomatik geçiş yapılmaz.""")
    cell("""#@title İsteğe bağlı GGUF dışa aktarımı
# İncelemeden sonra yalnız bu satırın başındaki # işaretini kaldırabilirsin.
# GGUF_HAZIRLA = True
if PROFIL=="tam" and GGUF_HAZIRLA:
    export=WORK/"gguf"
    run(PY,"-u","export_gguf.py",RUN,export)
    gguf=export/"payda-Q4_K_M.gguf"
    print("Soldaki Dosyalar panelinden indir",gguf)
    print("Yerelde Modelfile dosyasına FROM ./payda-Q4_K_M.gguf yaz.")
    print("Yeni etiketi oluşturmak için ollama create qwen3:payda-mat-v1 -f Modelfile")""")
    return {
        "nbformat": 4,
        "nbformat_minor": 0,
        "metadata": {
            "accelerator": "GPU",
            "kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
            "colab": {"name": NAME, "provenance": []},
        },
        "cells": cells,
    }


if __name__ == "__main__":
    (HERE / NAME).write_bytes((json.dumps(notebook(), indent=1, ensure_ascii=False) + "\n").encode())
