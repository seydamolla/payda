"""Elle seçilen tam koşunun Qwen3 q/v LoRA ağırlıklarını dosya dosya birleştirir."""

import argparse
import gc
import json
import shutil
import subprocess
import sys
from pathlib import Path

from corpus import check
from train import BASE, REVISION

LLAMA_REVISION = "3e09b6332076c062356d4fd3201247cb2d2b8d7d"


def merge_shard(src, dest, weights, scale):
    import torch
    from safetensors import safe_open
    from safetensors.torch import save_file

    layers = {}
    with safe_open(str(src), framework="pt", device="cpu") as handle:
        for name in handle.keys():  # noqa: SIM118 - safe_open bir dict değil
            value = handle.get_tensor(name)
            if name.endswith((".self_attn.q_proj.weight", ".self_attn.v_proj.weight")):
                prefix = "base_model.model." + name.removesuffix(".weight")
                a = weights.pop(prefix + ".lora_A.weight")
                b = weights.pop(prefix + ".lora_B.weight")
                delta = b.float() @ a.float()
                check(
                    value.shape == delta.shape and torch.isfinite(delta).all(), "Geçersiz adaptör matrisi"
                )
                value = (value.float() + scale * delta).to(value.dtype)
                check(torch.isfinite(value).all(), "Birleşimde geçersiz ağırlık")
            layers[name] = value
        save_file(layers, str(dest), metadata={"format": "pt"})


def merge(base, adapter, merged):
    from safetensors.torch import load_file

    cfg = json.loads((adapter / "adapter_config.json").read_text("utf8"))
    check(
        cfg["base_model_name_or_path"] == BASE
        and cfg["peft_type"] == "LORA"
        and set(cfg["target_modules"]) == {"q_proj", "v_proj"}
        and cfg["bias"] == "none"
        and not any(
            cfg.get(k)
            for k in (
                "use_rslora",
                "use_dora",
                "fan_in_fan_out",
                "modules_to_save",
                "rank_pattern",
                "alpha_pattern",
                "lora_bias",
            )
        ),
        "Bu dışa aktarma yalnız defterin ürettiği standart q/v LoRA içindir.",
    )
    scale = cfg["lora_alpha"] / cfg["r"]
    weights = load_file(str(adapter / "adapter_model.safetensors"), device="cpu")
    index = "model.safetensors.index.json"
    pieces = sorted(set(json.loads((base / index).read_text("utf8"))["weight_map"].values()))
    merged.mkdir()
    for file in (
        index,
        "config.json",
        "tokenizer_config.json",
        "tokenizer.json",
        "vocab.json",
        "merges.txt",
        "generation_config.json",
    ):
        shutil.copyfile(base / file, merged / file)
    for filename in pieces:
        print("Birleşen parça", filename, flush=True)
        merge_shard(base / filename, merged / filename, weights, scale)
        gc.collect()
    check(not weights, "Uygulanmayan adaptör katmanı var.")


def export(run, output):
    from huggingface_hub import snapshot_download

    meta = json.loads((run / "run.json").read_text("utf8"))
    check(
        meta["profile"] == "full"
        and meta["base"] == BASE
        and meta["revision"] == REVISION
        and meta.get("steps") == 250
        and meta.get("candidate"),
        "Tamamlanmış tam koşu gerekli.",
    )
    check(not output.exists(), "Dışa aktarma klasörü mevcut. Yeni yol seçin.")
    check(
        shutil.disk_usage(run).free >= 45 * 2**30,
        "Önbellekte temel model varsa yaklaşık 45 GiB boş disk ayırın.",
    )
    if not meta.get("eligible_for_review"):
        print("Uyarı • Otomatik ölçütlerde iyileşme doğrulanmadı. Çıktıyı yalnız inceleme için kullanın.")
    output.mkdir(parents=True)
    repo = output / "llama.cpp"
    base = Path(
        snapshot_download(BASE, revision=REVISION, allow_patterns=["*.safetensors", "*.json", "merges.txt"])
    )
    merged = output / "merged"
    build = repo / "build"

    def call(*argv):
        subprocess.run([str(a) for a in argv], check=True)

    call("git", "init", "-q", repo)
    call(
        "git",
        "-C",
        repo,
        "fetch",
        "-q",
        "--depth=1",
        "https://github.com/ggml-org/llama.cpp.git",
        LLAMA_REVISION,
    )
    call("git", "-C", repo, "checkout", "-q", "--detach", LLAMA_REVISION)
    call(sys.executable, "-m", "pip", "install", "-q", "--no-deps", repo / "gguf-py")
    call(
        "cmake",
        "-S",
        repo,
        "-B",
        build,
        "-DGGML_CUDA=OFF",
        "-DLLAMA_BUILD_TESTS=OFF",
        "-DLLAMA_BUILD_EXAMPLES=OFF",
        "-DLLAMA_BUILD_SERVER=OFF",
        "-DLLAMA_BUILD_TOOLS=ON",
        "-DCMAKE_BUILD_TYPE=Release",
        "-DLLAMA_CURL=OFF",
    )
    call("cmake", "--build", build, "--target", "llama-quantize", "-j", "2")
    merge(base, run / "adapter", merged)
    high = output / "payda-bf16.gguf"
    final = output / "payda-Q4_K_M.gguf"
    call(sys.executable, repo / "convert_hf_to_gguf.py", merged, "--outtype", "bf16", "--outfile", high)
    call(build / "bin/llama-quantize", high, final, "Q4_K_M")
    with final.open("rb") as f:
        check(f.read(4) == b"GGUF", "GGUF başlığı bulunamadı.")
    print("Ayrı Ollama aday dosyası", final)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    export(a.run, a.output)
