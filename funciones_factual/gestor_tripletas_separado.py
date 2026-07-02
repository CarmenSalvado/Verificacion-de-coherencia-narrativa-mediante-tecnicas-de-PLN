from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from BD.base_factual import guardar_hechos_libro
from configuracion.config import (
    DEFAULT_API_KEY,
    DEFAULT_BASE_URL,
    MODELO_HECHOS,
    MONGO_COLECCION_LIBROS,
    MONGO_DATABASE,
    MONGO_URI,
    RLM_CHUNK_CHARS,
    RLM_MAX_DEPTH,
    RLM_MAX_ITERATIONS,
    RLM_VERBOSE,
)
from funciones_factual.iniciar_RLM import extract_chapter_facts


# Limpia texto de campos sueltos.
def limpiar_campo(valor: Any) -> str:
    return " ".join(str(valor or "").strip().split())


def quitar_comillas_exteriores(valor: Any) -> str:
    texto = str(valor or "").strip()
    comillas = {
        '"': '"',
        "'": "'",
        "“": "”",
        "‘": "’",
    }
    while len(texto) >= 2 and texto[0] in comillas and texto[-1] == comillas[texto[0]]:
        texto = texto[1:-1].strip()
    return texto


def normalizar_entidad(valor: Any) -> str:
    return limpiar_campo(valor)


def normalizar_relacion(valor: Any) -> str:
    return limpiar_campo(str(valor or "").replace("_", " ")).casefold().replace(" ", "_")


def normalizar_para_clave(valor: Any) -> str:
    texto = quitar_comillas_exteriores(valor)
    texto = str(texto or "").replace("_", " ").casefold()
    texto = re.sub(r"[^\w\s]", " ", texto)
    return limpiar_campo(texto)


def normalizar_book_id(valor: Any) -> str:
    texto = str(valor or "").strip().casefold()
    texto = re.sub(r"[^a-z0-9]+", "_", texto)
    texto = re.sub(r"_+", "_", texto).strip("_")
    return texto or "book"


def construir_fact_id(book_id: str, chapter: int, fact_index: int) -> str:
    return f"{book_id}_ch{chapter}_fact_{fact_index:04d}"


def anadir_metadatos_hecho(
    hecho: dict[str, Any],
    *,
    book_id: str,
    chapter: int,
    chapter_label: str,
    fact_index: int,
) -> dict[str, Any]:
    return {
        "fact_id": construir_fact_id(book_id, chapter, fact_index),
        "book_id": book_id,
        "chapter": chapter,
        "chapter_label": chapter_label,
        **hecho,
    }


def localizar_span_copiado(texto_reportado: Any, texto_capitulo: str) -> str | None:
    cita = limpiar_campo(quitar_comillas_exteriores(texto_reportado))
    if not cita:
        return None
    if cita in texto_capitulo:
        return cita

    partes = [re.escape(parte) for parte in cita.split()]
    if not partes:
        return None
    coincidencia = re.search(r"\s+".join(partes), texto_capitulo)
    if coincidencia:
        return coincidencia.group(0)
    return None


# Normaliza una tripleta del modelo.
def normalizar_tripleta(
    tripleta: dict[str, Any],
    texto_capitulo: str,
) -> dict[str, Any] | None:
    sujeto = normalizar_entidad(tripleta.get("subject"))
    relacion = normalizar_relacion(tripleta.get("relation"))
    objeto = normalizar_entidad(tripleta.get("object"))
    evidence = localizar_span_copiado(tripleta.get("evidence"), texto_capitulo)

    # Descarta tripletas incompletas.
    if not sujeto or not relacion or not objeto or not evidence:
        return None

    normalizada = {
        "subject": sujeto,
        "relation": relacion,
        "object": objeto,
        "type": limpiar_campo(tripleta.get("type") or "other"),
        "evidence": evidence,
    }

    for campo in ("narrative_value", "persistence"):
        if campo in tripleta:
            normalizada[campo] = tripleta[campo]

    return normalizada


# Filtra errores y duplicados.
def filtrar_y_deduplicar_tripletas(
    tripletas: list[dict[str, Any]],
    texto_capitulo: str,
    claves_vistas: set[tuple[str, str, str]],
) -> list[dict[str, Any]]:
    aceptadas = []

    for tripleta in tripletas:
        normalizada = normalizar_tripleta(
            tripleta,
            texto_capitulo=texto_capitulo,
        )
        if normalizada is None:
            continue

        # La clave evita repetir el mismo hecho.
        clave = (
            normalizar_para_clave(normalizada["subject"]),
            normalizar_para_clave(normalizada["relation"]),
            normalizar_para_clave(normalizada["object"]),
        )
        if clave in claves_vistas:
            continue

        claves_vistas.add(clave)
        aceptadas.append(normalizada)

    return aceptadas


# Escribe registros JSONL.
def escribir_jsonl(ruta: Path, registros: list[dict[str, Any]]) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", encoding="utf-8") as archivo:
        for registro in registros:
            archivo.write(json.dumps(registro, ensure_ascii=False) + "\n")


def guardar_tripletas_en_bd(nombre_libro: str, tripletas: list[dict[str, Any]]) -> int:
    return guardar_hechos_libro(
        nombre_libro=nombre_libro,
        tripletas=tripletas,
        counterfactuals=[],
        mongo_uri=MONGO_URI,
        database_name=MONGO_DATABASE,
        collection_name=MONGO_COLECCION_LIBROS,
    )


def generar_hechos(
    nombre_libro: str,
    capitulos: list[dict[str, Any]],
    ruta_tripletas: Path,
    carpeta_logs: Path,
    *,
    guardar_bd: bool = False,
) -> dict[str, Any]:
    carpeta_logs.mkdir(parents=True, exist_ok=True)
    ruta_tripletas.parent.mkdir(parents=True, exist_ok=True)
    ruta_tripletas.write_text("", encoding="utf-8")
    claves_vistas: set[tuple[str, str, str]] = set()
    todas_las_tripletas = []
    book_id = normalizar_book_id(nombre_libro)

    for capitulo in capitulos:
        numero = int(capitulo["numero"])
        titulo = str(capitulo["titulo"])
        texto = str(capitulo["texto"])
        log_capitulo = carpeta_logs / f"cap{numero}"
        print(f"[LLM] cap{numero}: extrayendo hechos")

        respuesta_hechos = extract_chapter_facts(
            texto,
            chapter_number=numero,
            chapter_label=titulo,
            model_name=MODELO_HECHOS,
            base_url=DEFAULT_BASE_URL,
            api_key=DEFAULT_API_KEY,
            max_iterations=RLM_MAX_ITERATIONS,
            max_depth=RLM_MAX_DEPTH,
            log_dir=log_capitulo,
            verbose=RLM_VERBOSE,
            chunk_chars=RLM_CHUNK_CHARS,
        )
        tripletas_capitulo = filtrar_y_deduplicar_tripletas(
            respuesta_hechos.get("triples", []),
            texto_capitulo=texto,
            claves_vistas=claves_vistas,
        )
        tripletas_capitulo = [
            anadir_metadatos_hecho(
                tripleta,
                book_id=book_id,
                chapter=numero,
                chapter_label=titulo,
                fact_index=indice,
            )
            for indice, tripleta in enumerate(tripletas_capitulo, start=1)
        ]
        todas_las_tripletas.extend(tripletas_capitulo)
        with ruta_tripletas.open("a", encoding="utf-8") as archivo:
            for tripleta in tripletas_capitulo:
                archivo.write(json.dumps(tripleta, ensure_ascii=False) + "\n")

    guardados = None
    if guardar_bd:
        guardados = guardar_tripletas_en_bd(nombre_libro, todas_las_tripletas)

    return {
        "tripletas": todas_las_tripletas,
        "mongo_guardado": guardados,
        "ruta_tripletas": str(ruta_tripletas),
    }
