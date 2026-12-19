from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from gutenberg_cleaner import simple_cleaner

from BD.base_resumenes import guardar_resumenes_libro
from configuracion.config import (
    ARG_COUNTERFACTUALS_CHUNK_CHARS,
    ARG_COUNTERFACTUALS_INCLUIR_CHUNKS_RAPTOR,
    ARG_COUNTERFACTUALS_MAX_POR_CAPITULO,
    ARG_COUNTERFACTUALS_TOP_K,
    ARG_COUNTERFACTUALS_USAR_BD_RAPTOR,
    CARPETA_LIBROS,
    CARPETA_SALIDAS_ARGUMENTAL,
    CARPETA_SALIDAS_FACTUAL,
    CARPETA_TITULOS_LIBROS,
    TITULOS_POR_LIBRO,
    LIBRO_ACTUAL,
    LIBROS_ACTUALES,
    PIPELINE_GUARDAR_BD_RAPTOR,
    PIPELINE_RAPTOR_DESDE_CAPITULO,
    PIPELINE_RELAX_COUNTERFACTUAL_FILTERS,
    RLM_SKIP_INVALID_COUNTERFACTUALS,
)
from factual.generar_counterfactuals import (
    generar_counterfactuals_desde_archivo,
)
from argumental.generar_counterfactuals_argumentales import (
    generar_counterfactuals_argumentales_desde_archivo,
)
from funciones_RAPTOR.raptor_init import construir_resumenes_raptor
from funciones_factual.gestor_tripletas_separado import generar_hechos
from funciones_factual.reemplazar_counterfactuals import aplicar_counterfactuals_a_capitulos

def cargar_titulos_capitulos(nombre_archivo_libro: str) -> list[str]:
    nombre_titulos = TITULOS_POR_LIBRO.get(nombre_archivo_libro)
    if not nombre_titulos:
        return []

    ruta_titulos = CARPETA_TITULOS_LIBROS / nombre_titulos
    if not ruta_titulos.exists():
        return []

    return [
        linea.strip()
        for linea in ruta_titulos.read_text(encoding="utf-8").splitlines()
        if linea.strip()
        ]


def fragmento_titulo_regex(fragmento: str) -> str:
    partes = []
    for palabra in re.split(r"\s+", fragmento.strip()):
        escapada = "".join(
            r"['’]" if caracter in {"'", "’"} else re.escape(caracter)
            for caracter in palabra
        )
        partes.append(escapada)
    return r"[ \t]+".join(partes)


def patron_titulo(titulo: str) -> re.Pattern[str]:
    titulo = titulo.strip()
    coincidencia_capitulo = re.match(
        r"^(Chapter|CAP[IÍ]TULO)\s+([IVXLCDM\d]+)\.?\s+(.+)$",
        titulo,
        flags=re.IGNORECASE,
    )
    if coincidencia_capitulo:
        prefijo, numero, resto = coincidencia_capitulo.groups()
        patron_prefijo = fragmento_titulo_regex(prefijo)
        patron_numero = fragmento_titulo_regex(numero)
        resto_sin_punto = resto[:-1].rstrip() if resto.endswith(".") else resto
        patron_resto = fragmento_titulo_regex(resto_sin_punto)
        punto_final_opcional = r"\.?" if resto.endswith(".") else ""
        separador_titulo = r"(?:[ \t]+|\n[ \t]*(?:\n[ \t]*)?)"
        return re.compile(
            rf"(?m)^[ \t]*{patron_prefijo}[ \t]+{patron_numero}\.?"
            rf"{separador_titulo}{patron_resto}{punto_final_opcional}[^\n]*$",
            flags=re.IGNORECASE,
        )

    titulo_sin_punto = titulo[:-1].rstrip() if titulo.endswith(".") else titulo
    escapado = fragmento_titulo_regex(titulo_sin_punto)
    punto_final_opcional = r"\.?" if titulo.endswith(".") else ""
    return re.compile(
        rf"(?m)^[ \t]*{escapado}{punto_final_opcional}[ \t]*$",
        flags=re.IGNORECASE,
    )


def patron_marcador_capitulo(titulo: str) -> re.Pattern[str] | None:
    coincidencia_capitulo = re.match(
        r"^(Chapter|CAP[IÍ]TULO)\s+([IVXLCDM\d]+)\.?\s+.+$",
        titulo.strip(),
        flags=re.IGNORECASE,
    )
    if not coincidencia_capitulo:
        return None

    prefijo, numero = coincidencia_capitulo.groups()
    patron_prefijo = fragmento_titulo_regex(prefijo)
    patron_numero = fragmento_titulo_regex(numero)
    return re.compile(
        rf"(?m)^[ \t]*{patron_prefijo}[ \t]+{patron_numero}\.?[ \t]*$",
        flags=re.IGNORECASE,
    )


def posiciones_por_titulo(texto: str, titulos: list[str]) -> list[tuple[int, str]]:
    posiciones = []
    for titulo in titulos:
        coincidencias = list(patron_titulo(titulo).finditer(texto))
        patron_marcador = patron_marcador_capitulo(titulo)
        if patron_marcador:
            coincidencias.extend(patron_marcador.finditer(texto))
        if coincidencias:
            ultima_coincidencia = max(coincidencias, key=lambda item: item.start())
            posiciones.append((ultima_coincidencia.start(), titulo))
    return sorted(posiciones)


def dividir_por_titulos(texto: str, titulos: list[str]) -> list[dict[str, object]]:
    posiciones = posiciones_por_titulo(texto, titulos)
    if len(posiciones) < 2:
        return []

    capitulos = []
    for indice, (inicio, titulo) in enumerate(posiciones, start=1):
        fin = posiciones[indice][0] if indice < len(posiciones) else len(texto)
        contenido = texto[inicio:fin].strip()
        if contenido:
            capitulos.append(
                {
                    "numero": indice,
                    "titulo": titulo,
                    "texto": contenido,
                }
            )
    return capitulos


def dividir_por_patron_generico(texto: str) -> list[dict[str, object]]:
    patron = re.compile(r"(?im)^[ \t]*(?:CHAPTER|CAP[IÍ]TULO)[ \t]+([IVXLCDM\d]+)\b.*$")
    coincidencias_por_numero = {}
    for coincidencia in patron.finditer(texto):
        coincidencias_por_numero[coincidencia.group(1).upper()] = coincidencia
    coincidencias = sorted(coincidencias_por_numero.values(), key=lambda item: item.start())
    if len(coincidencias) < 2:
        return [{"numero": 1, "titulo": "CAPITULO 1", "texto": texto.strip()}]

    capitulos = []
    for indice, coincidencia in enumerate(coincidencias, start=1):
        fin = coincidencias[indice].start() if indice < len(coincidencias) else len(texto)
        capitulos.append(
            {
                "numero": indice,
                "titulo": coincidencia.group(0).strip(),
                "texto": texto[coincidencia.start():fin].strip(),
            }
        )
    return capitulos


def dividir_novela_en_capitulos(texto: str, nombre_archivo_libro: str) -> list[dict[str, object]]:
    titulos = cargar_titulos_capitulos(nombre_archivo_libro)
    capitulos = dividir_por_titulos(texto, titulos) if titulos else []
    return capitulos or dividir_por_patron_generico(texto)


def escribir_capitulos(capitulos: list[dict[str, object]], carpeta_capitulos: Path) -> None:
    carpeta_capitulos.mkdir(parents=True, exist_ok=True)
    for ruta_antigua in carpeta_capitulos.glob("cap*.txt"):
        if ruta_antigua.is_file():
            ruta_antigua.unlink()
    for capitulo in capitulos:
        numero = int(capitulo["numero"])
        ruta = carpeta_capitulos / f"cap{numero}.txt"
        ruta.write_text(str(capitulo["texto"]).strip() + "\n", encoding="utf-8")


def comprobar_ruta_tripletas(ruta_tripletas: Path, nombre_libro: str) -> None:
    if not ruta_tripletas.exists():
        raise FileNotFoundError(
            f"No existe el JSON/JSONL de tripletas para {nombre_libro}: {ruta_tripletas}"
        )


def texto_hasta_capitulo(capitulos: list[dict[str, object]], hasta_capitulo: int) -> str:
    return "\n\n".join(
        str(capitulo["texto"]).strip()
        for capitulo in capitulos
        if int(capitulo["numero"]) <= hasta_capitulo
    )


def construir_resumenes_raptor_incrementales(
    nombre_libro: str,
    capitulos: list[dict[str, object]],
    carpeta_argumental: Path,
    desde_capitulo: int = PIPELINE_RAPTOR_DESDE_CAPITULO,
    guardar_bd: bool = PIPELINE_GUARDAR_BD_RAPTOR,
) -> list[dict[str, object]]:
    carpeta_incremental = carpeta_argumental / "raptor_incremental"
    ruta_manifest = carpeta_incremental / "baterias_raptor.jsonl"
    registros = []

    carpeta_incremental.mkdir(parents=True, exist_ok=True)
    with ruta_manifest.open("w", encoding="utf-8") as manifest:
        for hasta_capitulo in range(desde_capitulo, len(capitulos) + 1):
            bateria = f"hasta_cap{hasta_capitulo}"
            ruta_raptor = (
                carpeta_incremental
                / bateria
                / f"{nombre_libro}_narrativa_raptor_{bateria}.pkl"
            )
            texto_incremental = texto_hasta_capitulo(capitulos, hasta_capitulo)
            print(f"[RAPTOR] construyendo resumenes {bateria}")
            construir_resumenes_raptor(texto_incremental, ruta_raptor)
            mongo_guardado = 0
            if guardar_bd:
                mongo_guardado = guardar_resumenes_libro(
                    nombre_libro=nombre_libro,
                    ruta_arbol=ruta_raptor,
                    hasta_capitulo=hasta_capitulo,
                )
            registro = {
                "nombre_libro": nombre_libro,
                "bateria": bateria,
                "hasta_capitulo": hasta_capitulo,
                "capitulos_incluidos": list(range(1, hasta_capitulo + 1)),
                "ruta_raptor": str(ruta_raptor),
                "mongo_guardado": bool(mongo_guardado),
                "mongo_key": f"resumenes_incrementales.{bateria}" if guardar_bd else None,
            }
            manifest.write(json.dumps(registro, ensure_ascii=False) + "\n")
            manifest.flush()
            registros.append(registro)

    return registros

def segmentar_libro(texto: str, archivo: str) -> list[dict[str, object]]:
    return dividir_novela_en_capitulos(simple_cleaner(texto).strip(), archivo)


def preparar_libro(nombre_archivo_libro: str) -> dict[str, object]:
    ruta_libro = CARPETA_LIBROS / nombre_archivo_libro
    if not ruta_libro.exists():
        raise FileNotFoundError(f"No existe el libro configurado: {ruta_libro}")

    nombre_libro = ruta_libro.stem
    capitulos = segmentar_libro(ruta_libro.read_text(encoding="utf-8"), nombre_archivo_libro)
    return {
        "archivo": nombre_archivo_libro,
        "nombre_libro": nombre_libro,
        "capitulos": capitulos,
    }


def rutas_salida_libro(nombre_libro: str) -> dict[str, Path]:
    carpeta_factual = CARPETA_SALIDAS_FACTUAL / nombre_libro
    carpeta_argumental = CARPETA_SALIDAS_ARGUMENTAL / nombre_libro
    return {
        "carpeta_argumental": carpeta_argumental,
        "carpeta_capitulos": carpeta_factual / "capitulos",
        "carpeta_counterfactuals": carpeta_factual / "counterfactuals",
        "carpeta_counterfactuals_argumentales": carpeta_argumental / "counterfactuals",
        "carpeta_logs": carpeta_factual / "LLM__logs",
        "carpeta_logs_counterfactuals": carpeta_factual / "CF__logs",
        "carpeta_logs_counterfactuals_argumentales": carpeta_argumental / "ARGCF__logs",
        "ruta_tripletas": carpeta_factual / "hechos_LLM.jsonl",
        "ruta_counterfactuals": carpeta_factual / "counterfactuals.jsonl",
        "ruta_counterfactuals_argumentales": carpeta_argumental / "counterfactuals_argumentales.jsonl",
        "ruta_cambios_counterfactual": carpeta_factual / "reemplazos.jsonl",
        "ruta_cambios_counterfactual_argumental": carpeta_argumental / "reemplazos.jsonl",
    }


def ejecutar_pipeline_hechos(
    nombre_archivo_libro: str = LIBRO_ACTUAL,
    *,
    guardar_bd_hechos: bool = False,
) -> dict[str, object]:
    contexto = preparar_libro(nombre_archivo_libro)
    nombre_libro = str(contexto["nombre_libro"])
    capitulos = contexto["capitulos"]
    rutas = rutas_salida_libro(nombre_libro)

    escribir_capitulos(capitulos, rutas["carpeta_capitulos"])

    resultado_hechos = generar_hechos(
        nombre_libro=nombre_libro,
        capitulos=capitulos,
        ruta_tripletas=rutas["ruta_tripletas"],
        carpeta_logs=rutas["carpeta_logs"],
        guardar_bd=guardar_bd_hechos,
    )
    print("Hechos listos")

    return {
        "libro": nombre_libro,
        "archivo": nombre_archivo_libro,
        "capitulos": len(capitulos),
        "tripletas": len(resultado_hechos.get("tripletas", [])),
        "mongo_guardado_hechos": resultado_hechos.get("mongo_guardado"),
        "ruta_tripletas": resultado_hechos.get("ruta_tripletas"),
    }


def ejecutar_pipeline_raptor(
    nombre_archivo_libro: str = LIBRO_ACTUAL,
    *,
    desde_capitulo_raptor: int = PIPELINE_RAPTOR_DESDE_CAPITULO,
    guardar_bd_raptor: bool = PIPELINE_GUARDAR_BD_RAPTOR,
) -> dict[str, object]:
    contexto = preparar_libro(nombre_archivo_libro)
    nombre_libro = str(contexto["nombre_libro"])
    capitulos = contexto["capitulos"]
    rutas = rutas_salida_libro(nombre_libro)

    raptor_incremental = construir_resumenes_raptor_incrementales(
        nombre_libro=nombre_libro,
        capitulos=capitulos,
        carpeta_argumental=rutas["carpeta_argumental"],
        desde_capitulo=desde_capitulo_raptor,
        guardar_bd=guardar_bd_raptor,
    )
    print("RAPTOR incremental listo")

    return {
        "libro": nombre_libro,
        "archivo": nombre_archivo_libro,
        "capitulos": len(capitulos),
        "raptor_incremental": len(raptor_incremental),
        "mongo_guardado_raptor": guardar_bd_raptor,
    }


def ejecutar_pipeline_counterfactuals(
    nombre_archivo_libro: str = LIBRO_ACTUAL,
    *,
    ruta_tripletas_existentes: Path | None = None,
    relajar_filtros_counterfactuals: bool = PIPELINE_RELAX_COUNTERFACTUAL_FILTERS,
) -> dict[str, object]:
    contexto = preparar_libro(nombre_archivo_libro)
    nombre_libro = str(contexto["nombre_libro"])
    capitulos = contexto["capitulos"]
    rutas = rutas_salida_libro(nombre_libro)

    escribir_capitulos(capitulos, rutas["carpeta_capitulos"])
    ruta_hechos = ruta_tripletas_existentes or rutas["ruta_tripletas"]
    comprobar_ruta_tripletas(ruta_hechos, nombre_libro)

    print(
        f"[pipeline] counterfactuals: generando desde {ruta_hechos} hacia "
        f"{rutas['ruta_counterfactuals']}",
        flush=True,
    )
    resultado_counterfactuals = generar_counterfactuals_desde_archivo(
        ruta_tripletas=ruta_hechos,
        ruta_salida=rutas["ruta_counterfactuals"],
        carpeta_capitulos=rutas["carpeta_capitulos"],
        carpeta_logs=rutas["carpeta_logs_counterfactuals"],
        relajar_filtros=relajar_filtros_counterfactuals,
    )
    print("[pipeline] counterfactuals: generacion terminada, aplicando cambios", flush=True)
    resultado_reemplazos = aplicar_counterfactuals_a_capitulos(
        carpeta_capitulos=rutas["carpeta_capitulos"],
        ruta_counterfactuals=rutas["ruta_counterfactuals"],
        carpeta_salida=rutas["carpeta_counterfactuals"],
        ruta_cambios_counterfactual=rutas["ruta_cambios_counterfactual"],
        skip_invalid=RLM_SKIP_INVALID_COUNTERFACTUALS,
    )

    print("Counterfactuals y reemplazos listos")
    return {
        "libro": nombre_libro,
        "archivo": nombre_archivo_libro,
        "capitulos": len(capitulos),
        "generador_counterfactuals": "tripletas_llm",
        "tripletas": len(resultado_counterfactuals.get("tripletas", [])),
        "counterfactuals": len(resultado_counterfactuals.get("counterfactuals", [])),
        "ruta_tripletas": resultado_counterfactuals.get("ruta_tripletas"),
        "ruta_counterfactuals": resultado_counterfactuals.get("ruta_counterfactuals"),
        "reemplazos": resultado_reemplazos,
    }


def ejecutar_pipeline_counterfactuals_factuales(
    nombre_archivo_libro: str = LIBRO_ACTUAL,
    *,
    ruta_tripletas_existentes: Path | None = None,
    relajar_filtros_counterfactuals: bool = PIPELINE_RELAX_COUNTERFACTUAL_FILTERS,
) -> dict[str, object]:
    contexto = preparar_libro(nombre_archivo_libro)
    nombre_libro = str(contexto["nombre_libro"])
    capitulos = contexto["capitulos"]
    rutas = rutas_salida_libro(nombre_libro)

    escribir_capitulos(capitulos, rutas["carpeta_capitulos"])
    ruta_hechos = ruta_tripletas_existentes or rutas["ruta_tripletas"]
    comprobar_ruta_tripletas(ruta_hechos, nombre_libro)

    print(
        f"[pipeline] counterfactuals_factuales: generando desde {ruta_hechos} hacia "
        f"{rutas['ruta_counterfactuals']}",
        flush=True,
    )
    resultado_counterfactuals = generar_counterfactuals_desde_archivo(
        ruta_tripletas=ruta_hechos,
        ruta_salida=rutas["ruta_counterfactuals"],
        carpeta_capitulos=rutas["carpeta_capitulos"],
        carpeta_logs=rutas["carpeta_logs_counterfactuals"],
        relajar_filtros=relajar_filtros_counterfactuals,
    )

    print("Counterfactuals factuales listos para filtrado manual")
    return {
        "libro": nombre_libro,
        "archivo": nombre_archivo_libro,
        "capitulos": len(capitulos),
        "generador_counterfactuals": "tripletas_llm",
        "tripletas": len(resultado_counterfactuals.get("tripletas", [])),
        "counterfactuals": len(resultado_counterfactuals.get("counterfactuals", [])),
        "ruta_tripletas": resultado_counterfactuals.get("ruta_tripletas"),
        "ruta_counterfactuals": resultado_counterfactuals.get("ruta_counterfactuals"),
    }


def ejecutar_pipeline_aplicar_counterfactuals_factuales(
    nombre_archivo_libro: str = LIBRO_ACTUAL,
    *,
    ruta_counterfactuals_factuales_filtrados: Path | None = None,
) -> dict[str, object]:
    if ruta_counterfactuals_factuales_filtrados is None:
        raise ValueError(
            "Para aplicar counterfactuals factuales debes pasar "
            "--counterfactuals-factuales-filtrados con el JSONL ya revisado."
        )

    ruta_counterfactuals = ruta_counterfactuals_factuales_filtrados
    if not ruta_counterfactuals.exists():
        raise FileNotFoundError(
            "No existe el JSON/JSONL de counterfactuals factuales "
            f"para {nombre_archivo_libro}: {ruta_counterfactuals}"
        )

    contexto = preparar_libro(nombre_archivo_libro)
    nombre_libro = str(contexto["nombre_libro"])
    capitulos = contexto["capitulos"]
    rutas = rutas_salida_libro(nombre_libro)

    escribir_capitulos(capitulos, rutas["carpeta_capitulos"])
    print(
        f"[pipeline] aplicar_counterfactuals_factuales: aplicando "
        f"{ruta_counterfactuals} hacia {rutas['carpeta_counterfactuals']}",
        flush=True,
    )
    resultado_reemplazos = aplicar_counterfactuals_a_capitulos(
        carpeta_capitulos=rutas["carpeta_capitulos"],
        ruta_counterfactuals=ruta_counterfactuals,
        carpeta_salida=rutas["carpeta_counterfactuals"],
        ruta_cambios_counterfactual=rutas["ruta_cambios_counterfactual"],
        skip_invalid=RLM_SKIP_INVALID_COUNTERFACTUALS,
    )

    print("Counterfactuals factuales aplicados")
    return {
        "libro": nombre_libro,
        "archivo": nombre_archivo_libro,
        "capitulos": len(capitulos),
        "ruta_counterfactuals_factuales": str(ruta_counterfactuals),
        "reemplazos": resultado_reemplazos,
    }


def ejecutar_pipeline_counterfactuals_argumentales(
    nombre_archivo_libro: str = LIBRO_ACTUAL,
    *,
    usar_bd_raptor_argumental: bool = ARG_COUNTERFACTUALS_USAR_BD_RAPTOR,
    carpeta_raptor_argumental: Path | None = None,
    top_k_argumental: int = ARG_COUNTERFACTUALS_TOP_K,
    max_por_capitulo_argumental: int = ARG_COUNTERFACTUALS_MAX_POR_CAPITULO,
    chunk_chars_argumental: int = ARG_COUNTERFACTUALS_CHUNK_CHARS,
    incluir_chunks_raptor: bool = ARG_COUNTERFACTUALS_INCLUIR_CHUNKS_RAPTOR,
) -> dict[str, object]:
    contexto = preparar_libro(nombre_archivo_libro)
    nombre_libro = str(contexto["nombre_libro"])
    capitulos = contexto["capitulos"]
    rutas = rutas_salida_libro(nombre_libro)

    escribir_capitulos(capitulos, rutas["carpeta_capitulos"])
    print(
        f"[pipeline] counterfactuals_argumentales: generando hacia "
        f"{rutas['ruta_counterfactuals_argumentales']}",
        flush=True,
    )
    resultado_counterfactuals = generar_counterfactuals_argumentales_desde_archivo(
        nombre_libro=nombre_libro,
        carpeta_capitulos=rutas["carpeta_capitulos"],
        ruta_salida=rutas["ruta_counterfactuals_argumentales"],
        carpeta_raptor=carpeta_raptor_argumental,
        usar_bd_raptor=usar_bd_raptor_argumental,
        carpeta_logs=rutas["carpeta_logs_counterfactuals_argumentales"],
        top_k=top_k_argumental,
        max_por_capitulo=max_por_capitulo_argumental,
        chunk_chars=chunk_chars_argumental,
        incluir_chunks_raptor=incluir_chunks_raptor,
    )

    print("Counterfactuals argumentales listos para filtrado manual")
    return {
        "libro": nombre_libro,
        "archivo": nombre_archivo_libro,
        "capitulos": len(capitulos),
        "generador_counterfactuals": "argumental_raptor_llm",
        "counterfactuals": len(resultado_counterfactuals.get("counterfactuals", [])),
        "ruta_counterfactuals": resultado_counterfactuals.get("ruta_counterfactuals"),
        "top_k": top_k_argumental,
        "max_por_capitulo": max_por_capitulo_argumental,
        "chunk_chars": chunk_chars_argumental,
    }


def ejecutar_pipeline_aplicar_counterfactuals_argumentales(
    nombre_archivo_libro: str = LIBRO_ACTUAL,
    *,
    ruta_counterfactuals_argumentales_filtrados: Path | None = None,
) -> dict[str, object]:
    if ruta_counterfactuals_argumentales_filtrados is None:
        raise ValueError(
            "Para aplicar counterfactuals argumentales debes pasar "
            "--counterfactuals-argumentales-filtrados con el JSONL ya revisado."
        )

    ruta_counterfactuals = ruta_counterfactuals_argumentales_filtrados
    if not ruta_counterfactuals.exists():
        raise FileNotFoundError(
            "No existe el JSON/JSONL de counterfactuals argumentales "
            f"para {nombre_archivo_libro}: {ruta_counterfactuals}"
        )

    contexto = preparar_libro(nombre_archivo_libro)
    nombre_libro = str(contexto["nombre_libro"])
    capitulos = contexto["capitulos"]
    rutas = rutas_salida_libro(nombre_libro)

    escribir_capitulos(capitulos, rutas["carpeta_capitulos"])
    print(
        f"[pipeline] aplicar_counterfactuals_argumentales: aplicando "
        f"{ruta_counterfactuals} hacia {rutas['carpeta_counterfactuals_argumentales']}",
        flush=True,
    )
    resultado_reemplazos = aplicar_counterfactuals_a_capitulos(
        carpeta_capitulos=rutas["carpeta_capitulos"],
        ruta_counterfactuals=ruta_counterfactuals,
        carpeta_salida=rutas["carpeta_counterfactuals_argumentales"],
        ruta_cambios_counterfactual=rutas["ruta_cambios_counterfactual_argumental"],
        skip_invalid=RLM_SKIP_INVALID_COUNTERFACTUALS,
    )

    print("Counterfactuals argumentales aplicados")
    return {
        "libro": nombre_libro,
        "archivo": nombre_archivo_libro,
        "capitulos": len(capitulos),
        "ruta_counterfactuals_argumentales": str(ruta_counterfactuals),
        "reemplazos": resultado_reemplazos,
    }


def ejecutar_pipelines_libros(
    nombres_archivo_libros: list[str] | tuple[str, ...] = LIBROS_ACTUALES,
    *,
    pipeline: str = "hechos",
    ruta_tripletas_existentes: Path | None = None,
    desde_capitulo_raptor: int = PIPELINE_RAPTOR_DESDE_CAPITULO,
    guardar_bd_hechos: bool = False,
    guardar_bd_raptor: bool = PIPELINE_GUARDAR_BD_RAPTOR,
    relajar_filtros_counterfactuals: bool = PIPELINE_RELAX_COUNTERFACTUAL_FILTERS,
    usar_bd_raptor_argumental: bool = ARG_COUNTERFACTUALS_USAR_BD_RAPTOR,
    carpeta_raptor_argumental: Path | None = None,
    top_k_argumental: int = ARG_COUNTERFACTUALS_TOP_K,
    max_por_capitulo_argumental: int = ARG_COUNTERFACTUALS_MAX_POR_CAPITULO,
    chunk_chars_argumental: int = ARG_COUNTERFACTUALS_CHUNK_CHARS,
    incluir_chunks_raptor: bool = ARG_COUNTERFACTUALS_INCLUIR_CHUNKS_RAPTOR,
    ruta_counterfactuals_factuales_filtrados: Path | None = None,
    ruta_counterfactuals_argumentales_filtrados: Path | None = None,
) -> list[dict[str, object]]:
    pipelines_validos = {
        "hechos",
        "raptor",
        "counterfactuals",
        "counterfactuals_factuales",
        "aplicar_counterfactuals_factuales",
        "counterfactuals_argumentales",
        "aplicar_counterfactuals_argumentales",
    }
    if pipeline not in pipelines_validos:
        raise ValueError(f"pipeline debe ser uno de: {', '.join(sorted(pipelines_validos))}.")
    if not nombres_archivo_libros:
        raise ValueError("No hay libros configurados en LIBROS_ACTUALES.")

    resultados = []
    for nombre_archivo_libro in nombres_archivo_libros:
        print(f"[pipeline] libro: {nombre_archivo_libro}", flush=True)
        if pipeline == "hechos":
            resultado = ejecutar_pipeline_hechos(
                nombre_archivo_libro=nombre_archivo_libro,
                guardar_bd_hechos=guardar_bd_hechos,
            )
        elif pipeline == "raptor":
            resultado = ejecutar_pipeline_raptor(
                nombre_archivo_libro=nombre_archivo_libro,
                desde_capitulo_raptor=desde_capitulo_raptor,
                guardar_bd_raptor=guardar_bd_raptor,
            )
        elif pipeline == "counterfactuals":
            resultado = ejecutar_pipeline_counterfactuals(
                nombre_archivo_libro=nombre_archivo_libro,
                ruta_tripletas_existentes=ruta_tripletas_existentes,
                relajar_filtros_counterfactuals=relajar_filtros_counterfactuals,
            )
        elif pipeline == "counterfactuals_factuales":
            resultado = ejecutar_pipeline_counterfactuals_factuales(
                nombre_archivo_libro=nombre_archivo_libro,
                ruta_tripletas_existentes=ruta_tripletas_existentes,
                relajar_filtros_counterfactuals=relajar_filtros_counterfactuals,
            )
        elif pipeline == "aplicar_counterfactuals_factuales":
            resultado = ejecutar_pipeline_aplicar_counterfactuals_factuales(
                nombre_archivo_libro=nombre_archivo_libro,
                ruta_counterfactuals_factuales_filtrados=(
                    ruta_counterfactuals_factuales_filtrados
                ),
            )
        elif pipeline == "counterfactuals_argumentales":
            resultado = ejecutar_pipeline_counterfactuals_argumentales(
                nombre_archivo_libro=nombre_archivo_libro,
                usar_bd_raptor_argumental=usar_bd_raptor_argumental,
                carpeta_raptor_argumental=carpeta_raptor_argumental,
                top_k_argumental=top_k_argumental,
                max_por_capitulo_argumental=max_por_capitulo_argumental,
                chunk_chars_argumental=chunk_chars_argumental,
                incluir_chunks_raptor=incluir_chunks_raptor,
            )
        else:
            resultado = ejecutar_pipeline_aplicar_counterfactuals_argumentales(
                nombre_archivo_libro=nombre_archivo_libro,
                ruta_counterfactuals_argumentales_filtrados=(
                    ruta_counterfactuals_argumentales_filtrados
                ),
            )
        resultados.append(resultado)
    return resultados


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ejecuta pipelines del TFG.")
    parser.add_argument(
        "libros",
        nargs="*",
        help="Archivos de libros a procesar. Por defecto usa LIBROS_ACTUALES.",
    )
    parser.add_argument(
        "--pipeline",
        choices=(
            "hechos",
            "raptor",
            "counterfactuals",
            "counterfactuals_factuales",
            "aplicar_counterfactuals_factuales",
            "counterfactuals_argumentales",
            "aplicar_counterfactuals_argumentales",
        ),
        default="hechos",
        help=(
            "'hechos' extrae tripletas factuales con el LLM. "
            "'raptor' construye resumenes RAPTOR incrementales. "
            "'counterfactuals' genera y aplica cambios sobre el texto "
            "usando tripletas ya generadas. "
            "'counterfactuals_factuales' genera candidatos factuales para "
            "filtrado manual. "
            "'aplicar_counterfactuals_factuales' aplica un JSONL factual "
            "ya revisado al texto. "
            "'counterfactuals_argumentales' genera candidatos con RAPTOR "
            "hasta n-1 para filtrado manual. "
            "'aplicar_counterfactuals_argumentales' aplica un JSONL argumental "
            "ya revisado al texto."
        ),
    )
    parser.add_argument(
        "--tripletas-existentes",
        type=Path,
        help=(
            "JSON/JSONL de hechos para counterfactuals o "
            "counterfactuals_factuales. Si no se pasa, usa la ruta de hechos "
            "por defecto del libro."
        ),
    )
    parser.add_argument(
        "--desde-capitulo-raptor",
        type=int,
        default=PIPELINE_RAPTOR_DESDE_CAPITULO,
        help="Primer capitulo acumulado para construir RAPTOR incremental.",
    )
    parser.add_argument(
        "--guardar-bd-hechos",
        action="store_true",
        default=False,
        help=(
            "Para --pipeline hechos, guarda tambien las tripletas en MongoDB."
        ),
    )
    parser.add_argument(
        "--no-guardar-bd-hechos",
        action="store_false",
        dest="guardar_bd_hechos",
        default=argparse.SUPPRESS,
        help=(
            "Compatibilidad: no guarda tripletas en MongoDB, que ya es el valor por defecto."
        ),
    )
    parser.add_argument(
        "--guardar-bd-raptor",
        action="store_true",
        dest="guardar_bd_raptor",
        default=PIPELINE_GUARDAR_BD_RAPTOR,
        help=(
            "Para --pipeline raptor, guarda tambien los resumenes en MongoDB."
        ),
    )
    parser.add_argument(
        "--no-guardar-bd-raptor",
        action="store_false",
        dest="guardar_bd_raptor",
        default=argparse.SUPPRESS,
        help=(
            "Compatibilidad: no guarda resumenes en MongoDB, que ya es el valor por defecto."
        ),
    )
    parser.add_argument(
        "--relajar-filtros-counterfactuals",
        action="store_true",
        help=(
            "Para counterfactuals o counterfactuals_factuales, acepta mas "
            "candidatos aplicables relajando equivalencias textuales estrictas."
        ),
    )
    parser.add_argument(
        "--filtros-estrictos-counterfactuals",
        action="store_true",
        help=(
            "Para counterfactuals o counterfactuals_factuales, usa las "
            "validaciones textuales estrictas originales."
        ),
    )
    parser.add_argument(
        "--top-k-argumental",
        type=int,
        default=ARG_COUNTERFACTUALS_TOP_K,
        help="Numero de nodos RAPTOR previos recuperados por capitulo.",
    )
    parser.add_argument(
        "--carpeta-raptor-argumental",
        type=Path,
        help=(
            "Carpeta local con RAPTOR incremental para "
            "counterfactuals_argumentales cuando se usa "
            "RAPTOR local. Por defecto usa "
            "salidas/argumental/{libro}/raptor_incremental."
        ),
    )
    parser.add_argument(
        "--usar-bd-raptor-argumental",
        action="store_true",
        dest="usar_bd_raptor_argumental",
        default=ARG_COUNTERFACTUALS_USAR_BD_RAPTOR,
        help=(
            "Para counterfactuals_argumentales, lee RAPTOR desde MongoDB."
        ),
    )
    parser.add_argument(
        "--no-usar-bd-raptor-argumental",
        action="store_false",
        dest="usar_bd_raptor_argumental",
        default=argparse.SUPPRESS,
        help=(
            "Compatibilidad: usa RAPTOR local, que ya es el valor por defecto."
        ),
    )
    parser.add_argument(
        "--max-por-capitulo-argumental",
        type=int,
        default=ARG_COUNTERFACTUALS_MAX_POR_CAPITULO,
        help="Maximo de candidatos argumentales aceptados por capitulo.",
    )
    parser.add_argument(
        "--chunk-chars-argumental",
        type=int,
        default=ARG_COUNTERFACTUALS_CHUNK_CHARS,
        help="Tamano aproximado de los chunks grandes enviados al LLM.",
    )
    parser.add_argument(
        "--raptor-incluir-chunks",
        action="store_true",
        help=(
            "Para counterfactuals_argumentales, recupera tambien chunks de "
            "layer 0. Por defecto se excluyen los nodos hoja copiados."
        ),
    )
    parser.add_argument(
        "--counterfactuals-argumentales-filtrados",
        type=Path,
        help=(
            "JSON/JSONL de counterfactuals argumentales ya filtrados para "
            "--pipeline aplicar_counterfactuals_argumentales."
        ),
    )
    parser.add_argument(
        "--counterfactuals-factuales-filtrados",
        type=Path,
        help=(
            "JSON/JSONL de counterfactuals factuales ya filtrados para "
            "--pipeline aplicar_counterfactuals_factuales."
        ),
    )
    args = parser.parse_args()
    if (
        args.pipeline == "aplicar_counterfactuals_factuales"
        and args.counterfactuals_factuales_filtrados is None
    ):
        parser.error(
            "--pipeline aplicar_counterfactuals_factuales requiere "
            "--counterfactuals-factuales-filtrados."
        )
    if (
        args.pipeline == "aplicar_counterfactuals_argumentales"
        and args.counterfactuals_argumentales_filtrados is None
    ):
        parser.error(
            "--pipeline aplicar_counterfactuals_argumentales requiere "
            "--counterfactuals-argumentales-filtrados."
        )
    return args


if __name__ == "__main__":
    args = parse_args()
    resultados = ejecutar_pipelines_libros(
        args.libros or LIBROS_ACTUALES,
        pipeline=args.pipeline,
        ruta_tripletas_existentes=args.tripletas_existentes,
        desde_capitulo_raptor=args.desde_capitulo_raptor,
        guardar_bd_hechos=args.guardar_bd_hechos,
        guardar_bd_raptor=args.guardar_bd_raptor,
        relajar_filtros_counterfactuals=(
            args.relajar_filtros_counterfactuals
            or (
                PIPELINE_RELAX_COUNTERFACTUAL_FILTERS
                and not args.filtros_estrictos_counterfactuals
            )
        ),
        usar_bd_raptor_argumental=args.usar_bd_raptor_argumental,
        carpeta_raptor_argumental=args.carpeta_raptor_argumental,
        top_k_argumental=args.top_k_argumental,
        max_por_capitulo_argumental=args.max_por_capitulo_argumental,
        chunk_chars_argumental=args.chunk_chars_argumental,
        incluir_chunks_raptor=args.raptor_incluir_chunks,
        ruta_counterfactuals_factuales_filtrados=(
            args.counterfactuals_factuales_filtrados
        ),
        ruta_counterfactuals_argumentales_filtrados=(
            args.counterfactuals_argumentales_filtrados
        ),
    )
    print(json.dumps(resultados, ensure_ascii=False, indent=2))
