"""PAYDA V4 Local AI Engine package."""

from .concept_extractor import ConceptExtractor
from .content_generator import ContentGenerator
from .model_benchmark import ModelBenchmark
from .model_manager import ModelManager, query_memory_snapshot
from .ollama_client import (
    DEFAULT_OLLAMA_URL,
    OllamaClient,
    OllamaConnectionError,
    OllamaError,
    OllamaGenerateResult,
    OllamaOfflineSecurityError,
    OllamaResponseError,
)
from .prompt_engine import PromptEngine, find_forbidden_terms
from .retry_manager import RetryExhaustedError, RetryManager
from .schemas import (
    AnswerKeyEntry,
    ConceptExtractionResult,
    EvaluationCriterion,
    GeneratedItem,
    GeneratedVariant,
    GenerationFinding,
    GenerationOutput,
    GenerationRequest,
    HardwareProfile,
    ModelBenchmarkSummary,
    ModelRecommendation,
    OllamaRuntimeOptions,
    SourceBlockInput,
    VariantSupportConfig,
)

__all__ = [
    "AnswerKeyEntry",
    "ConceptExtractionResult",
    "ConceptExtractor",
    "ContentGenerator",
    "DEFAULT_OLLAMA_URL",
    "EvaluationCriterion",
    "GeneratedItem",
    "GeneratedVariant",
    "GenerationFinding",
    "GenerationOutput",
    "GenerationRequest",
    "HardwareProfile",
    "ModelBenchmark",
    "ModelBenchmarkSummary",
    "ModelManager",
    "ModelRecommendation",
    "OllamaClient",
    "OllamaConnectionError",
    "OllamaError",
    "OllamaGenerateResult",
    "OllamaOfflineSecurityError",
    "OllamaResponseError",
    "OllamaRuntimeOptions",
    "PromptEngine",
    "RetryExhaustedError",
    "RetryManager",
    "SourceBlockInput",
    "VariantSupportConfig",
    "find_forbidden_terms",
    "query_memory_snapshot",
]
