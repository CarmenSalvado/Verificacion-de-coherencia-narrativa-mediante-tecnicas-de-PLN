from __future__ import annotations

import httpx
import logging
import os
import re
import sys
from pathlib import Path

from configuracion.config import (
    DEFAULT_API_KEY,
    DEFAULT_BASE_URL,
    MODELO_NARRATIVA,
    RAPTOR_CHUNK_TOKENS,
    RAPTOR_EMBEDDING_DEVICE_ENV,
    RAPTOR_EMBEDDING_MODEL_NAME,
    RAPTOR_EMPTY_RESPONSE_RETRIES,
    RAPTOR_NUMBA_CACHE_DIR,
    RAPTOR_NUMBA_DISABLE_JIT,
    RAPTOR_OLLAMA_TIMEOUT_SECONDS,
    RAPTOR_QA_TEMPERATURE,
    RAPTOR_SUMMARY_TEMPERATURE,
    RAPTOR_SUMMARY_TOKENS,
    RAPTOR_TREE_LAYERS,
    CARPETA_RAPTOR_EXTERNO,
)

# Ajusta numba para evitar problemas de cache.
os.environ.setdefault("NUMBA_DISABLE_JIT", RAPTOR_NUMBA_DISABLE_JIT)
RAPTOR_NUMBA_CACHE_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("NUMBA_CACHE_DIR", str(RAPTOR_NUMBA_CACHE_DIR))

# Permite importar RAPTOR externo.
if str(CARPETA_RAPTOR_EXTERNO) not in sys.path:
    sys.path.insert(0, str(CARPETA_RAPTOR_EXTERNO))

from openai import OpenAI


logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)


# Cliente OpenAI-compatible; el nombre Ollama es historico.
def crear_cliente_ollama() -> OpenAI:
    return OpenAI(
        base_url=DEFAULT_BASE_URL,
        api_key=DEFAULT_API_KEY,
        http_client=httpx.Client(timeout=RAPTOR_OLLAMA_TIMEOUT_SECONDS),
    )


# Extrae texto de la respuesta.
def extract_response_text(response) -> str:
    if not response.choices:
        return ""

    content = response.choices[0].message.content
    if isinstance(content, str):
        return content.strip()

    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
            elif hasattr(item, "text"):
                parts.append(str(item.text))
        return "\n".join(part for part in parts if part.strip()).strip()

    return ""


# Genera resumen extractivo de respaldo.
def extractive_summary(context: str, max_tokens: int) -> str:
    normalized = " ".join(str(context).split())
    if not normalized:
        return ""

    target_words = max(40, int(max_tokens * 0.75))
    sentences = re.split(r"(?<=[.!?])\s+", normalized)
    selected = []
    word_count = 0

    for sentence in sentences:
        words = sentence.split()
        if selected and word_count + len(words) > target_words:
            break
        selected.append(sentence)
        word_count += len(words)

    if not selected:
        selected = [" ".join(normalized.split()[:target_words])]

    return " ".join(selected).strip()


# Modelo de resumen para backends OpenAI-compatible.
class OllamaSummarizationModel:
    def __init__(self, client: OpenAI, model: str = MODELO_NARRATIVA):
        self.client = client
        self.model = model

    def summarize(self, context, max_tokens=300):
        last_error = None
        for attempt in range(1, RAPTOR_EMPTY_RESPONSE_RETRIES + 1):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You summarize literary narrative for a narrative coherence system. "
                                "Preserve factual details: characters, places, objects, events, temporal order, "
                                "relationships, and state changes. Return a non-empty summary. Do not invent information."
                            ),
                        },
                        {
                            "role": "user",
                            "content": (
                                "Summarize the following narrative fragment in clear prose. "
                                "Return only the summary text, with no markdown and no preamble.\n\n"
                                f"{context}"
                            ),
                        },
                    ],
                    temperature=RAPTOR_SUMMARY_TEMPERATURE,
                    max_tokens=max_tokens,
                )
                summary = extract_response_text(response)
                if summary:
                    return summary

                last_error = "empty assistant content"
                logging.warning(
                    "LLM backend returned an empty summary with model %s (attempt %s/%s).",
                    self.model,
                    attempt,
                    RAPTOR_EMPTY_RESPONSE_RETRIES,
                )
            except Exception as error:
                last_error = error
                logging.warning(
                    "LLM backend summarization failed with model %s (attempt %s/%s): %s",
                    self.model,
                    attempt,
                    RAPTOR_EMPTY_RESPONSE_RETRIES,
                    error,
                )

        fallback = extractive_summary(context, max_tokens)
        logging.warning(
            "Using extractive fallback summary after LLM backend failed to produce text: %s",
            last_error,
        )
        return fallback


# Modelo QA por si se quiere anhadir QA sobre los resumenes raptor. Compatible con vLLM
class OllamaQAModel:
    def __init__(self, client: OpenAI, model: str = MODELO_NARRATIVA):
        self.client = client
        self.model = model

    def answer_question(self, context, question):
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You answer questions using only the provided narrative context. "
                        "If the answer is not supported, say that it is not known from the context."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Context:\n{context}\n\nQuestion:\n{question}",
                },
            ],
            temperature=RAPTOR_QA_TEMPERATURE,
        )
        answer = extract_response_text(response)
        if not answer:
            raise RuntimeError("LLM backend returned an empty answer.")
        return answer


# Elige CPU o CUDA.
def choose_embedding_device() -> str:
    configured_device = os.getenv(RAPTOR_EMBEDDING_DEVICE_ENV)
    if configured_device:
        return configured_device

    try:
        import torch
    except ImportError:
        return "cpu"

    return "cuda" if torch.cuda.is_available() else "cpu"


# Modelo local de embeddings.
class LocalSBertEmbeddingModel:
    def __init__(self, model_name: str, device: str):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model_name, device=device)

    def create_embedding(self, text):
        return self.model.encode(text)


# Importa RAPTOR con tokenizador simple.
def importar_raptor():
    import tiktoken

    class TokenizadorSimple:
        def encode(self, text, *args, **kwargs):
            return re.findall(r"\S+", str(text))

    tiktoken.get_encoding = lambda _nombre: TokenizadorSimple()

    from raptor import (
        BaseEmbeddingModel,
        BaseQAModel,
        BaseSummarizationModel,
        RetrievalAugmentation,
        RetrievalAugmentationConfig,
    )

    return (
        BaseEmbeddingModel,
        BaseQAModel,
        BaseSummarizationModel,
        RetrievalAugmentation,
        RetrievalAugmentationConfig,
    )


# Crea la configuracion RAPTOR.
def crear_configuracion_raptor():
    (
        BaseEmbeddingModel,
        BaseQAModel,
        BaseSummarizationModel,
        _,
        RetrievalAugmentationConfig,
    ) = importar_raptor()

    class RaptorOllamaSummarizationModel(
        OllamaSummarizationModel,
        BaseSummarizationModel,
    ):
        pass

    class RaptorOllamaQAModel(OllamaQAModel, BaseQAModel): #puede ser util en version futura
        pass

    class RaptorLocalSBertEmbeddingModel(
        LocalSBertEmbeddingModel,
        BaseEmbeddingModel,
    ):
        pass

    client = crear_cliente_ollama()
    # Inicializa embeddings locales.
    embedding_model = RaptorLocalSBertEmbeddingModel(
        model_name=RAPTOR_EMBEDDING_MODEL_NAME,
        device=choose_embedding_device(),
    )
    return RetrievalAugmentationConfig(
        summarization_model=RaptorOllamaSummarizationModel(client, MODELO_NARRATIVA),
        qa_model=RaptorOllamaQAModel(client, MODELO_NARRATIVA),
        embedding_model=embedding_model,
        tb_max_tokens=RAPTOR_CHUNK_TOKENS,
        tb_summarization_length=RAPTOR_SUMMARY_TOKENS,
        tb_num_layers=RAPTOR_TREE_LAYERS,
    )


# Construye y guarda el arbol RAPTOR.
def construir_resumenes_raptor(texto: str, ruta_salida: Path) -> Path:
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    _, _, _, RetrievalAugmentation, _ = importar_raptor()
    raptor_index = RetrievalAugmentation(config=crear_configuracion_raptor())
    raptor_index.add_documents(texto)
    raptor_index.save(ruta_salida)
    return ruta_salida
