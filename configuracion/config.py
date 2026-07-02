import json
import os
from pathlib import Path


def env_str(nombre: str, defecto: str) -> str:
    return os.getenv(nombre, defecto)


def env_int(nombre: str, defecto: int) -> int:
    valor = os.getenv(nombre)
    if valor is None or valor == "":
        return defecto
    return int(valor)


def env_float(nombre: str, defecto: float) -> float:
    valor = os.getenv(nombre)
    if valor is None or valor == "":
        return defecto
    return float(valor)


def env_bool(nombre: str, defecto: bool) -> bool:
    valor = os.getenv(nombre)
    if valor is None or valor == "":
        return defecto
    return valor.strip().lower() in {"1", "true", "yes", "y", "si", "on"}


def env_path(nombre: str, defecto: Path | str) -> Path:
    return Path(os.getenv(nombre, str(defecto))).expanduser()


def env_list(nombre: str, defecto: list[str]) -> list[str]:
    valor = os.getenv(nombre)
    if valor is None or valor == "":
        return defecto
    return [item.strip() for item in valor.split(",") if item.strip()]


def env_json_dict(nombre: str, defecto: dict[str, str]) -> dict[str, str]:
    valor = os.getenv(nombre)
    if valor is None or valor == "":
        return defecto
    cargado = json.loads(valor)
    if not isinstance(cargado, dict):
        raise ValueError(f"{nombre} debe ser un objeto JSON.")
    return {str(clave): str(valor) for clave, valor in cargado.items()}

# Libros que ejecuta el pipeline principal.
LIBROS_ACTUALES = env_list(
    "LIBROS_ACTUALES",
    ["jh.txt", "oz.txt", "peterpan.txt", "alice.txt", "pinocho.txt", "holmes.txt", "hood.txt", "mtc.txt", "odisea.txt", "doriangray.txt"],
)

# Alias historico para scripts que esperan un unico libro.
LIBRO_ACTUAL = env_str("LIBRO_ACTUAL", LIBROS_ACTUALES[0])
TITULOS_POR_LIBRO = env_json_dict(
    "TITULOS_POR_LIBRO",
    {
        "jh.txt": "jekyll_titulos.txt",
        "oz.txt": "oz_titulos.txt",
        "peterpan.txt": "peterpan_titulos.txt",
        "alice.txt": "alice_titulos.txt",
        "pinocho.txt": "pinocho_titulos.txt",
        "holmes.txt": "holmes_titulos.txt",
        "hood.txt": "hood_titulos.txt",
        "mtc.txt": "mtc_titulos.txt",
        "odisea.txt": "odisea_titulos.txt",
    },
)

# Cliente OpenAI-compatible
LLM_REQUEST_TIMEOUT_SECONDS = env_float("LLM_REQUEST_TIMEOUT_SECONDS", 180.0)
LLM_CONNECT_TIMEOUT_SECONDS = env_float("LLM_CONNECT_TIMEOUT_SECONDS", 20.0)
LLM_MAX_RETRIES = env_int("LLM_MAX_RETRIES", 0)
LLM_HTTP_TIMEOUT_NONE = env_bool("LLM_HTTP_TIMEOUT_NONE", True)


# Rutas
RAIZ_PROYECTO = env_path("RAIZ_PROYECTO", Path(__file__).resolve().parents[1])
CARPETA_CONFIGURACION = env_path("CARPETA_CONFIGURACION", RAIZ_PROYECTO / "configuracion")
CARPETA_LIBROS = env_path("CARPETA_LIBROS", CARPETA_CONFIGURACION / "libros")
CARPETA_TITULOS_LIBROS = env_path("CARPETA_TITULOS_LIBROS", CARPETA_CONFIGURACION / "titulos_libros")
CARPETA_SALIDAS = env_path("CARPETA_SALIDAS", RAIZ_PROYECTO / "salidas")
CARPETA_SALIDAS_FACTUAL = env_path("CARPETA_SALIDAS_FACTUAL", CARPETA_SALIDAS / "factual")
CARPETA_SALIDAS_ARGUMENTAL = env_path("CARPETA_SALIDAS_ARGUMENTAL", CARPETA_SALIDAS / "argumental")
CARPETA_RAPTOR_EXTERNO = env_path("CARPETA_RAPTOR_EXTERNO", RAIZ_PROYECTO / "externos" / "raptor")
CARPETA_RLM_LOGS_POR_DEFECTO = env_path("CARPETA_RLM_LOGS_POR_DEFECTO", CARPETA_SALIDAS / "RLM_logs")
PATH_NOVELAS = env_path("PATH_NOVELAS", RAIZ_PROYECTO / "data" / "narrativeqa")
VISUALIZADOR_HOST = env_str("VISUALIZADOR_HOST", "0.0.0.0")
VISUALIZADOR_PORT = env_int("VISUALIZADOR_PORT", 5555)
VISUALIZADOR_CARPETA_SALIDAS_FACTUAL = env_path(
    "VISUALIZADOR_CARPETA_SALIDAS_FACTUAL",
    CARPETA_SALIDAS / "factual",
)
VISUALIZADOR_CARPETA_SALIDAS_ARGUMENTAL = env_path(
    "VISUALIZADOR_CARPETA_SALIDAS_ARGUMENTAL",
    CARPETA_SALIDAS_ARGUMENTAL,
)

# MongoDB
MONGO_URI = env_str("MONGO_URI", "mongodb://localhost:27017")
MONGO_DATABASE = env_str("MONGO_DATABASE", "tfg")
MONGO_COLECCION_LIBROS = env_str("MONGO_COLECCION_LIBROS", "libros")
MONGO_SERVER_SELECTION_TIMEOUT_MS = env_int("MONGO_SERVER_SELECTION_TIMEOUT_MS", 5000)

# LLM base
MODELO_HECHOS = env_str("MODELO_HECHOS", "Qwen/Qwen2.5-14B-Instruct")

DEFAULT_BASE_URL = env_str("DEFAULT_BASE_URL", env_str("OPENAI_BASE_URL", "http://localhost:8000/v1"))
DEFAULT_API_KEY = env_str("DEFAULT_API_KEY", env_str("OPENAI_API_KEY", "EMPTY"))


RLM_MAX_ITERATIONS = env_int("RLM_MAX_ITERATIONS", 8)
RLM_MAX_DEPTH = env_int("RLM_MAX_DEPTH", 1)
RLM_CHUNK_CHARS = env_int("RLM_CHUNK_CHARS", 7000)
RLM_LLM_TEMPERATURE = env_float("RLM_LLM_TEMPERATURE", 0.0)
RLM_LLM_MAX_TOKENS = env_int("RLM_LLM_MAX_TOKENS", 4000)
RLM_REPAIR_TEMPERATURE = env_float("RLM_REPAIR_TEMPERATURE", 0.0)
RLM_REPAIR_MAX_TOKENS = env_int("RLM_REPAIR_MAX_TOKENS", RLM_LLM_MAX_TOKENS)
RLM_HTTP_TIMEOUT_NONE = env_bool("RLM_HTTP_TIMEOUT_NONE", False)
RLM_REQUEST_TIMEOUT_SECONDS = env_float("RLM_REQUEST_TIMEOUT_SECONDS", 5.0)
RLM_CONNECT_TIMEOUT_SECONDS = env_float("RLM_CONNECT_TIMEOUT_SECONDS", 5.0)
RLM_BATCH_MAX_WORKERS = env_int("RLM_BATCH_MAX_WORKERS", 8)
RLM_EVIDENCE_MAX_CHARS = env_int("RLM_EVIDENCE_MAX_CHARS", 240)
RLM_NARRATIVE_VALUE_MIN = env_int("RLM_NARRATIVE_VALUE_MIN", 1)
RLM_NARRATIVE_VALUE_MAX = env_int("RLM_NARRATIVE_VALUE_MAX", 4)
RLM_CF_LIMIT = env_int("RLM_CF_LIMIT", 15)
RLM_CF_MIN = env_int("RLM_CF_MIN", 5)
RLM_VERBOSE = env_bool("RLM_VERBOSE", False)
RLM_SKIP_INVALID_COUNTERFACTUALS = env_bool("RLM_SKIP_INVALID_COUNTERFACTUALS", True)

# Pipeline principal
PIPELINE_RAPTOR_DESDE_CAPITULO = env_int("PIPELINE_RAPTOR_DESDE_CAPITULO", 3)
PIPELINE_GUARDAR_BD_RAPTOR = env_bool("PIPELINE_GUARDAR_BD_RAPTOR", True)
PIPELINE_RELAX_COUNTERFACTUAL_FILTERS = env_bool("PIPELINE_RELAX_COUNTERFACTUAL_FILTERS", True)

# Counterfactuals factuales
COUNTERFACTUALS_TEMPERATURA = env_float("COUNTERFACTUALS_TEMPERATURA", 0.2)
COUNTERFACTUALS_REPAIR_TEMPERATURA = env_float("COUNTERFACTUALS_REPAIR_TEMPERATURA", 0.0)
COUNTERFACTUALS_MAX_TOKENS = env_int("COUNTERFACTUALS_MAX_TOKENS", 4000)
COUNTERFACTUALS_BATCH_SIZE = env_int("COUNTERFACTUALS_BATCH_SIZE", 0)
COUNTERFACTUALS_MAX_POR_LLAMADA = env_int("COUNTERFACTUALS_MAX_POR_LLAMADA", 5)
COUNTERFACTUALS_ESCRITURA_INCREMENTAL = env_bool("COUNTERFACTUALS_ESCRITURA_INCREMENTAL", True)
COUNTERFACTUALS_APPEND_SALIDA = env_bool("COUNTERFACTUALS_APPEND_SALIDA", False)

# Counterfactuals argumentales
ARG_COUNTERFACTUALS_TEMPERATURA = env_float("ARG_COUNTERFACTUALS_TEMPERATURA", 0.2)
ARG_COUNTERFACTUALS_MAX_TOKENS = env_int("ARG_COUNTERFACTUALS_MAX_TOKENS", 4000)
ARG_COUNTERFACTUALS_TOP_K = env_int("ARG_COUNTERFACTUALS_TOP_K", 5)
ARG_COUNTERFACTUALS_MAX_POR_CAPITULO = env_int("ARG_COUNTERFACTUALS_MAX_POR_CAPITULO", 5)
ARG_COUNTERFACTUALS_CHUNK_CHARS = env_int("ARG_COUNTERFACTUALS_CHUNK_CHARS", 8000)
ARG_COUNTERFACTUALS_MAX_SPAN_CHARS = env_int("ARG_COUNTERFACTUALS_MAX_SPAN_CHARS", 600)
ARG_COUNTERFACTUALS_USAR_BD_RAPTOR = env_bool("ARG_COUNTERFACTUALS_USAR_BD_RAPTOR", True)
ARG_COUNTERFACTUALS_INCLUIR_CHUNKS_RAPTOR = env_bool("ARG_COUNTERFACTUALS_INCLUIR_CHUNKS_RAPTOR", False)
ARG_COUNTERFACTUALS_ESCRITURA_INCREMENTAL = env_bool("ARG_COUNTERFACTUALS_ESCRITURA_INCREMENTAL", True)
ARG_COUNTERFACTUALS_APPEND_SALIDA = env_bool("ARG_COUNTERFACTUALS_APPEND_SALIDA", False)

# Métricas de incoherencias factuales
METRICAS_FACTUALES_MODELO = env_str("METRICAS_FACTUALES_MODELO", "Qwen/Qwen2.5-14B-Instruct")
METRICAS_ARGUMENTALES_MODELO = env_str("METRICAS_ARGUMENTALES_MODELO", "Qwen/Qwen2.5-14B-Instruct")
METRICAS_FACTUALES_BASE_URL = env_str("METRICAS_FACTUALES_BASE_URL", DEFAULT_BASE_URL)
METRICAS_FACTUALES_API_KEY = env_str("METRICAS_FACTUALES_API_KEY", DEFAULT_API_KEY)
METRICAS_FACTUALES_TEMPERATURA = env_float("METRICAS_FACTUALES_TEMPERATURA", 0.0)
METRICAS_FACTUALES_MAX_TOKENS = env_int("METRICAS_FACTUALES_MAX_TOKENS", 4000)
METRICAS_FACTUALES_CAPITULOS_ORIGINALES = env_path(
    "METRICAS_FACTUALES_CAPITULOS_ORIGINALES",
    CARPETA_SALIDAS_FACTUAL / Path(LIBRO_ACTUAL).stem / "capitulos",
)
METRICAS_FACTUALES_CAPITULOS_ERRORES = env_path(
    "METRICAS_FACTUALES_CAPITULOS_ERRORES",
    CARPETA_SALIDAS_FACTUAL / Path(LIBRO_ACTUAL).stem / "counterfactuals",
)
METRICAS_FACTUALES_JSONL = env_path(
    "METRICAS_FACTUALES_JSONL",
    CARPETA_SALIDAS_FACTUAL / Path(LIBRO_ACTUAL).stem / "metricas_incoherencias.jsonl",
)
METRICAS_FACTUALES_BD_JSONL = env_path(
    "METRICAS_FACTUALES_BD_JSONL",
    CARPETA_SALIDAS_FACTUAL / Path(LIBRO_ACTUAL).stem / "metricas_incoherencias_bd.jsonl",
)
METRICAS_FACTUALES_MANUAL_CAPITULOS_ORIGINALES = env_path(
    "METRICAS_FACTUALES_MANUAL_CAPITULOS_ORIGINALES",
    CARPETA_SALIDAS_FACTUAL / Path(LIBRO_ACTUAL).stem / "capitulos",
)
METRICAS_FACTUALES_MANUAL_CAPITULOS_ERRORES = env_path(
    "METRICAS_FACTUALES_MANUAL_CAPITULOS_ERRORES",
    CARPETA_SALIDAS_FACTUAL / Path(LIBRO_ACTUAL).stem / "counterfactuals",
)
METRICAS_FACTUALES_MANUAL_JSONL = env_path(
    "METRICAS_FACTUALES_MANUAL_JSONL",
    CARPETA_SALIDAS_FACTUAL / Path(LIBRO_ACTUAL).stem / "metricas_incoherencias_manual.jsonl",
)
METRICAS_FACTUALES_GPT_CAPITULOS_ORIGINALES = env_path(
    "METRICAS_FACTUALES_GPT_CAPITULOS_ORIGINALES",
    CARPETA_SALIDAS_FACTUAL / Path(LIBRO_ACTUAL).stem / "capitulos",
)
METRICAS_FACTUALES_GPT_CAPITULOS_ERRORES = env_path(
    "METRICAS_FACTUALES_GPT_CAPITULOS_ERRORES",
    CARPETA_SALIDAS_FACTUAL / Path(LIBRO_ACTUAL).stem / "counterfactuals_GPT",
)
METRICAS_FACTUALES_GPT_BD_JSONL = env_path(
    "METRICAS_FACTUALES_GPT_BD_JSONL",
    CARPETA_SALIDAS_FACTUAL / Path(LIBRO_ACTUAL).stem / "metricas_incoherencias_bd_gpt.jsonl",
)

# Evaluacion
EVALUACION_DESDE_CAPITULO = env_int("EVALUACION_DESDE_CAPITULO", 2)
EVALUACION_TIPO = env_str("EVALUACION_TIPO", "todo")
EVALUACION_MODOS_FACTUALES = env_list(
    "EVALUACION_MODOS_FACTUALES",
    ["factual_text_only", "factual_triplets"],
)
EVALUACION_MODOS_ARGUMENTALES = env_list(
    "EVALUACION_MODOS_ARGUMENTALES",
    ["raptor_topk", "raptor_all", "text_only"],
)
EVALUACION_RLM_MODOS = env_list(
    "EVALUACION_RLM_MODOS",
    ["rlm_chunks", "rlm_chunks_triplets"],
)
EVALUACION_RLM_CAMPOS_TRIPLETAS = env_list(
    "EVALUACION_RLM_CAMPOS_TRIPLETAS",
    ["subject", "object", "relation", "evidence"],
)
EVALUACION_RLM_TOP_K_TRIPLETAS = env_int("EVALUACION_RLM_TOP_K_TRIPLETAS", 40)
EVALUACION_RLM_MIN_SCORE_TRIPLETAS = env_float("EVALUACION_RLM_MIN_SCORE_TRIPLETAS", 1.0)
EVALUACION_RLM_TOP_K_TEXT_CHUNKS = env_int("EVALUACION_RLM_TOP_K_TEXT_CHUNKS", 8)
EVALUACION_RLM_MIN_SCORE_TEXT_CHUNKS = env_float("EVALUACION_RLM_MIN_SCORE_TEXT_CHUNKS", 1.0)
EVALUACION_RLM_MAX_QUERIES = env_int("EVALUACION_RLM_MAX_QUERIES", 8)
EVALUACION_RLM_QUERY_MAX_CHARS = env_int("EVALUACION_RLM_QUERY_MAX_CHARS", 800)
EVALUACION_RLM_QUERY_REASON_MAX_CHARS = env_int("EVALUACION_RLM_QUERY_REASON_MAX_CHARS", 240)
EVALUACION_ARGUMENTAL_TOP_K = env_int("EVALUACION_ARGUMENTAL_TOP_K", 3)
EVALUACION_RAPTOR_FUENTE = env_str("EVALUACION_RAPTOR_FUENTE", "mongodb")

# Incoherencias narrativas
MODELO_NARRATIVA = env_str("MODELO_NARRATIVA", "Qwen/Qwen2.5-14B-Instruct")
RAPTOR_EMBEDDING_MODEL_NAME = env_str("RAPTOR_EMBEDDING_MODEL_NAME", "sentence-transformers/paraphrase-multilingual-mpnet-base-v2")
RAPTOR_CHUNK_TOKENS = env_int("RAPTOR_CHUNK_TOKENS", 350)
RAPTOR_SUMMARY_TOKENS = env_int("RAPTOR_SUMMARY_TOKENS", 250)
RAPTOR_TREE_LAYERS = env_int("RAPTOR_TREE_LAYERS", 6)
RAPTOR_SUMMARY_TEMPERATURE = env_float("RAPTOR_SUMMARY_TEMPERATURE", 0.1)
RAPTOR_QA_TEMPERATURE = env_float("RAPTOR_QA_TEMPERATURE", 0.0)
RAPTOR_OLLAMA_TIMEOUT_SECONDS = env_int("RAPTOR_OLLAMA_TIMEOUT_SECONDS", 180)
RAPTOR_EMPTY_RESPONSE_RETRIES = env_int("RAPTOR_EMPTY_RESPONSE_RETRIES", 3)
RAPTOR_EMBEDDING_DEVICE_ENV = env_str("RAPTOR_EMBEDDING_DEVICE_ENV", "RAPTOR_EMBEDDING_DEVICE")
RAPTOR_NUMBA_CACHE_DIR = env_path("RAPTOR_NUMBA_CACHE_DIR", "/tmp/raptor_numba_cache")
RAPTOR_NUMBA_DISABLE_JIT = env_str("RAPTOR_NUMBA_DISABLE_JIT", "1")
MODELO_COUNTERFACTUALS_ARGUMENTALES = env_str("MODELO_COUNTERFACTUALS_ARGUMENTALES","Qwen/Qwen2.5-14B-Instruct")
