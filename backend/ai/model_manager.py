"""Hardware detection, model selection, and memory/speed tuning for local Ollama."""

from __future__ import annotations

import os
import subprocess

import psutil

from .ollama_client import OllamaClient, OllamaError
from .schemas import HardwareProfile, ModelRecommendation, OllamaRuntimeOptions

# Curated catalog prioritizing strong Turkish instruction-following and local VRAM fit.
_MODEL_CATALOG: tuple[tuple[str, str, float, str, int, int], ...] = (
    # (name, family, size_hint_gb, turkish_rating, min_vram_mb, min_ram_gb)
    ("qwen3:8b", "qwen", 5.2, "strong", 7_500, 12),
    ("qwen3:4b-instruct", "qwen", 2.5, "strong", 4_000, 8),
    ("qwen2.5:14b-instruct-q4_K_M", "qwen", 9.0, "strong", 11_000, 16),
    ("qwen2.5:7b-instruct-q4_K_M", "qwen", 4.7, "strong", 6_000, 8),
    ("gemma2:9b-instruct-q4_K_M", "gemma", 5.5, "strong", 7_500, 12),
    ("qwen2.5:7b", "qwen", 4.7, "strong", 6_000, 8),
    ("gemma3:4b", "gemma", 3.3, "good", 4_000, 6),
    ("qwen2.5:3b-instruct-q4_K_M", "qwen", 2.0, "good", 3_000, 4),
    ("qwen2.5:3b", "qwen", 2.0, "good", 3_000, 4),
    ("gemma3:1b", "gemma", 0.9, "fair", 0, 2),
    ("qwen2.5:1.5b", "qwen", 1.0, "fair", 0, 2),
)


def _infer_family(model_name: str) -> str:
    lowered = model_name.lower()
    if "qwen" in lowered:
        return "qwen"
    if "gemma" in lowered:
        return "gemma"
    return "other"


def _query_nvidia_smi() -> dict[str, str | int | None]:
    """Query GPU specs via nvidia-smi without external network or extra deps."""
    try:
        proc = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.free,memory.used,driver_version",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return {}

    if proc.returncode != 0 or not proc.stdout.strip():
        return {}

    first_line = proc.stdout.strip().splitlines()[0]
    parts = [p.strip() for p in first_line.split(",")]
    if len(parts) < 5:
        return {}

    def _to_int(raw: str) -> int | None:
        try:
            return int(float(raw))
        except ValueError:
            return None

    cuda_version: str | None = None
    try:
        header_proc = subprocess.run(
            ["nvidia-smi"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if header_proc.returncode == 0:
            for line in header_proc.stdout.splitlines():
                for marker in ("CUDA Version:", "CUDA UMD Version:"):
                    if marker in line:
                        after = line.split(marker, 1)[1].strip()
                        cuda_version = after.split()[0].rstrip("|").strip() or None
                        break
                if cuda_version:
                    break
    except (OSError, subprocess.SubprocessError):
        cuda_version = None

    return {
        "gpu_name": parts[0] or None,
        "vram_total_mb": _to_int(parts[1]),
        "vram_free_mb": _to_int(parts[2]),
        "vram_used_mb": _to_int(parts[3]),
        "driver_version": parts[4] or None,
        "cuda_version": cuda_version,
    }


def query_memory_snapshot() -> dict[str, float | int | None]:
    """Capture current RAM (GB) and NVIDIA VRAM (MB) usage for benchmarking."""
    mem = psutil.virtual_memory()
    gpu = _query_nvidia_smi()
    return {
        "ram_used_gb": round((mem.total - mem.available) / (1024**3), 3),
        "ram_available_gb": round(mem.available / (1024**3), 3),
        "vram_used_mb": gpu.get("vram_used_mb") if isinstance(gpu.get("vram_used_mb"), int) else None,
        "vram_free_mb": gpu.get("vram_free_mb") if isinstance(gpu.get("vram_free_mb"), int) else None,
    }


class ModelUnavailable(OllamaError):
    """The local server is reachable but has no usable model."""


def _text_candidate(name: str) -> bool:
    return isinstance(name, str) and bool(name.strip()) and not any(
        token in name.lower() for token in ("embed", "cloud", "rerank", "bge-", "all-minilm")
    )


def select_local_model(installed: list[str], preferred: str | None = None) -> str:
    """Use one policy for interactive lessons, the web queue and mobile."""
    configured = preferred or os.getenv("PAYDA_MODEL", "").strip()
    candidates = [name for name in installed if _text_candidate(name)]
    if configured:
        for name in candidates:
            if name.removesuffix(":latest") == configured.removesuffix(":latest"):
                return name
        raise ModelUnavailable("Seçilen yerel model bulunamadı. PAYDA_MODEL ve Ollama listesini kontrol edin.")
    if not candidates:
        raise ModelUnavailable("Ollama’da uygun yerel metin modeli bulunamadı. Model listesini kontrol edin.")

    def score(name: str):
        lower = name.lower()
        family = 2 if "qwen" in lower else 1 if "gemma" in lower else 0
        order = {"qwen3:8b": 3, "qwen3:4b-instruct": 2, "llama3.2:latest": 1}
        return (order.get(lower, 0), "coder" not in lower, family, "instruct" in lower, name)

    return max(candidates, key=score)


class ModelManager:
    """Selects and optimizes local Ollama models for the current machine."""

    def __init__(self, ollama_client: OllamaClient | None = None) -> None:
        self.client = ollama_client

    def detect_hardware(self) -> HardwareProfile:
        mem = psutil.virtual_memory()
        gpu = _query_nvidia_smi()
        vram_total = gpu.get("vram_total_mb")
        vram_free = gpu.get("vram_free_mb")
        return HardwareProfile(
            gpu_available=isinstance(vram_total, int) and vram_total > 0,
            gpu_name=str(gpu["gpu_name"]) if gpu.get("gpu_name") else None,
            vram_total_mb=vram_total if isinstance(vram_total, int) else None,
            vram_free_mb=vram_free if isinstance(vram_free, int) else None,
            cuda_version=str(gpu["cuda_version"]) if gpu.get("cuda_version") else None,
            driver_version=str(gpu["driver_version"]) if gpu.get("driver_version") else None,
            ram_total_gb=round(mem.total / (1024**3), 2),
            ram_available_gb=round(mem.available / (1024**3), 2),
            cpu_logical_cores=os.cpu_count() or 1,
        )

    def list_installed_models(self) -> list[str]:
        if self.client is None:
            return []
        try:
            return self.client.list_model_names()
        except OllamaError:
            return []

    def recommend_models(
        self,
        hardware: HardwareProfile | None = None,
        installed_models: list[str] | None = None,
    ) -> list[ModelRecommendation]:
        """Return ordered local model recommendations tailored to VRAM/RAM."""
        hw = hardware or self.detect_hardware()
        installed = installed_models if installed_models is not None else self.list_installed_models()
        vram_mb = hw.vram_total_mb or 0
        recs: list[ModelRecommendation] = []
        seen: set[str] = set()

        base_options = self.build_runtime_options(hardware=hw)

        # Recommend already-installed models first so offline usage works immediately.
        for name in sorted(installed, key=lambda n: n != "qwen3:8b"):
            if not _text_candidate(name) or name in seen:
                continue
            seen.add(name)
            family = _infer_family(name)
            is_coder = "coder" in name.lower()
            note = (
                "Already installed locally; works offline immediately, "
                "but coder tuning is less ideal for Turkish pedagogy than instruct models."
                if is_coder
                else "Already installed locally; ready for offline inference."
            )
            recs.append(
                ModelRecommendation(
                    model_name=name,
                    family=family if family in {"qwen", "gemma"} else "other",  # type: ignore[arg-type]
                    size_hint_gb=next((e[2] for e in _MODEL_CATALOG if e[0] == name),
                                      4.7 if "7b" in name.lower() else 3.0),
                    turkish_rating="fair" if is_coder else "good",
                    role="installed_local",
                    reason=note,
                    recommended_num_ctx=base_options.num_ctx,
                    recommended_num_gpu=base_options.num_gpu or 0,
                    recommended_keep_alive=base_options.keep_alive,
                )
            )

        eligible = [
            entry
            for entry in _MODEL_CATALOG
            if vram_mb >= entry[4] and hw.ram_total_gb >= entry[5]
        ]
        if not eligible:
            eligible = list(_MODEL_CATALOG[-2:])

        for idx, (name, family, size_gb, tr_rating, min_vram, _min_ram) in enumerate(eligible):
            if name in seen:
                continue
            seen.add(name)
            role = "primary" if idx == 0 else "fast_fallback"
            if role == "fast_fallback" and len([r for r in recs if r.role == "fast_fallback"]) >= 2:
                continue
            reason = (
                f"Fits {hw.vram_total_mb} MiB VRAM GPU with {hw.ram_total_gb:.1f} GB RAM "
                f"(catalog threshold: {min_vram} MiB VRAM)."
                if hw.gpu_available
                else f"CPU-friendly candidate for {hw.ram_total_gb:.1f} GB RAM system."
            )
            recs.append(
                ModelRecommendation(
                    model_name=name,
                    family=family,  # type: ignore[arg-type]
                    size_hint_gb=size_gb,
                    turkish_rating=tr_rating,  # type: ignore[arg-type]
                    role=role,  # type: ignore[arg-type]
                    reason=reason,
                    recommended_num_ctx=base_options.num_ctx,
                    recommended_num_gpu=base_options.num_gpu or 0,
                    recommended_keep_alive=base_options.keep_alive,
                )
            )
        return recs

    def select_best_available_model(
        self,
        preferred_model: str | None = None,
        hardware: HardwareProfile | None = None,
        installed_models: list[str] | None = None,
    ) -> str:
        """Choose the best model available offline without downloading."""
        if installed_models is None:
            installed_models = self.client.list_model_names() if self.client else []
        return select_local_model(installed_models, preferred_model)

    def build_runtime_options(
        self,
        *,
        hardware: HardwareProfile | None = None,
        temperature: float = 0.25,
        num_predict: int = 2048,
        low_memory: bool | None = None,
        seed: int | None = None,
    ) -> OllamaRuntimeOptions:
        """Tune num_ctx, GPU offload, thread count, batch size, and keep_alive."""
        hw = hardware or self.detect_hardware()
        is_low_ram = low_memory if low_memory is not None else hw.ram_available_gb < 4.5

        if hw.gpu_available and (hw.vram_total_mb or 0) >= 11_000:
            num_ctx = 8192 if not is_low_ram else 4096
            num_batch = 512
            num_gpu = 99
            keep_alive = "10m"
        elif hw.gpu_available and (hw.vram_total_mb or 0) >= 6_000:
            # RTX 4060 8 GB tier: keep context conservative when host RAM is tight.
            num_ctx = 3072 if is_low_ram else 4096
            num_batch = 256 if is_low_ram else 512
            num_gpu = 99
            keep_alive = "3m" if is_low_ram else "5m"
        elif hw.gpu_available:
            num_ctx = 2048
            num_batch = 128
            num_gpu = 24
            keep_alive = "2m"
        else:
            num_ctx = 2048 if is_low_ram else 3072
            num_batch = 128
            num_gpu = 0
            keep_alive = "2m"

        # Leave headroom for OS and mobile dev server processes.
        num_thread = max(2, min(12, hw.cpu_logical_cores // 2))
        return OllamaRuntimeOptions(
            temperature=temperature,
            top_p=0.9,
            num_ctx=num_ctx,
            num_predict=num_predict,
            num_gpu=num_gpu,
            num_thread=num_thread,
            num_batch=num_batch,
            keep_alive=keep_alive,
            seed=seed,
        )
