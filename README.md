<div align="center">

# Narrative Consistency Checker

### Keep your novel consistent while you write.

An AI-assisted workspace that helps authors track facts, characters, relationships,
and plot threads as their novel grows, catching contradictions before readers do.

</div>

![Narrative Consistency Checker demo](visualizador/readme.gif)

<p align="center">
  <a href="https://vimeo.com/1218858794"><strong>▶ Watch the demo video</strong></a>
</p>

## Make narrative coherence measurable

Long novels become harder to keep consistent as they grow: facts drift, relationships
change, and plot-level contradictions can hide chapters away from their evidence.
Narrative Consistency Checker helps authors spot those problems during the writing
process and trace each warning back to the relevant parts of the story.

## One workspace, the full experiment

- **Build a narrative memory** from chapter-level facts and hierarchical RAPTOR summaries.
- **Catch factual and plot contradictions** while the novel is still being written.
- **Generate controlled contradictions** at both factual and plot level.
- **Benchmark detection strategies** using raw text, structured triples, or retrieved summaries.
- **Inspect every result visually** through an interactive reader, story map, and knowledge graph.
- **Run pipelines and evaluations** from the same browser-based workspace.

---

# TFG USC - Verificacion de coherencia narrativa mediante tecnicas de PLN

Pipeline para generar y evaluar incoherencias narrativas factuales y argumentales en novelas.

## Preparacion

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

export OPENAI_BASE_URL="http://localhost:8000/v1"
export OPENAI_API_KEY="EMPTY"
```

Los modelos y rutas se cambian en `configuracion/config.py`.

## Carpetas

| Carpeta | Contenido |
| --- | --- |
| `configuracion/libros/` | Obras originales usadas como entrada. |
| `dataset_QWEN/factual/` | Capitulos, hechos y versiones factuales modificadas para varias obras. |
| `dataset_QWEN/argumental/` | Resumenes incrementales RAPTOR, ejemplos contrafactuales argumentales filtrados y versiones modificadas para varias obras. |
| `resultados_TFG/` | Resultados finales del TFG por modelo y tipo de evaluacion. |
| `salidas/` | Salidas nuevas si se ejecuta el pipeline localmente. |

Las obras originales se recopilaron desde Project Gutenberg. Las versiones modificadas son artefactos derivados de este proyecto y no pertenecen ni estan asociadas a Project Gutenberg.
Asimismo, en el directorio /externos se incluye el código de RAPTOR utilizado como dependencia externa para la generación de resúmenes jerárquicos. Dicho código no forma parte de la contribución propia de este trabajo y se mantiene separado del resto del proyecto para diferenciarlo del código desarrollado específicamente para esta memoria.

## Comandos basicos

Por defecto no se usa MongoDB: todo lee/escribe ficheros locales.

```bash
# Extraer hechos factuales
python ejecutar_pipeline.py pinocho.txt --pipeline hechos

# Generar candidatos factuales para filtrado manual
python ejecutar_pipeline.py pinocho.txt --pipeline counterfactuals_factuales

# Aplicar candidatos factuales ya filtrados
python ejecutar_pipeline.py pinocho.txt \
  --pipeline aplicar_counterfactuals_factuales \
  --counterfactuals-factuales-filtrados salidas/factual/pinocho/counterfactuals_filtrados.jsonl

# Construir memoria RAPTOR local
python ejecutar_pipeline.py pinocho.txt --pipeline raptor

# Generar candidatos argumentales con RAPTOR local
python ejecutar_pipeline.py pinocho.txt --pipeline counterfactuals_argumentales

# Aplicar candidatos argumentales ya filtrados
python ejecutar_pipeline.py pinocho.txt \
  --pipeline aplicar_counterfactuals_argumentales \
  --counterfactuals-argumentales-filtrados salidas/argumental/pinocho/counterfactuals_argumentales_filtrados.jsonl
```

## Detección de incoherencias

```bash
python evaluacion/evaluar_incoherencias.py --libro pinocho --tipo todo #hace ambos
python evaluacion/evaluar_incoherencias.py --libro pinocho --tipo factual
python evaluacion/evaluar_incoherencias.py --libro pinocho --tipo argumental
```

## MongoDB opcional

MongoDB no es necesario por defecto. Para usarlo explicitamente:

```bash
python ejecutar_pipeline.py pinocho.txt --pipeline hechos --guardar-bd-hechos
python ejecutar_pipeline.py pinocho.txt --pipeline raptor --guardar-bd-raptor
python ejecutar_pipeline.py pinocho.txt --pipeline counterfactuals_argumentales --usar-bd-raptor-argumental

python evaluacion/evaluar_incoherencias.py --libro pinocho --tipo factual --usar-bd-tripletas
python evaluacion/evaluar_incoherencias.py --libro pinocho --tipo argumental --raptor-fuente mongodb
```

## Visualizador local

```bash
python3 visualizador/server.py
# http://127.0.0.1:5555
```

El visualizador lee datos reales, ejecuta el pipeline y el evaluador, permite cancelar procesos y calcula precision, recall y F1. Su configuracion esta centralizada en `visualizador/config.json`:

- `paths`: scripts, libros fuente, raices de lectura y salida, y nombres o plantillas de todos los artefactos.
- `books`: nombre visible, icono, fichero fuente y capitulo inicial de cada libro.
- `defaults`: puntos iniciales de lectura/evaluacion y modos activos.
- `labels`: nombres visibles de tipos, modos y etapas.

Las rutas pueden ser absolutas o relativas a la raiz del proyecto. Las raices de datos se consultan en orden, por lo que `salidas/` puede sobreescribir artefactos concretos de `dataset_QWEN/` sin ocultar el resto del corpus.

Para usar otro fichero completo de configuracion:

```bash
python3 visualizador/server.py --config /ruta/a/visualizador.json
# equivalente: VISUALIZADOR_CONFIG=/ruta/a/visualizador.json python3 visualizador/server.py
```

Tambien se admiten overrides por entorno: `CARPETA_LIBROS`, `CARPETA_SALIDAS_FACTUAL`, `CARPETA_SALIDAS_ARGUMENTAL`, `VISUALIZADOR_FACTUAL_DIRS`, `VISUALIZADOR_ARGUMENTAL_DIRS`, `VISUALIZADOR_EVALUACION_DIRS`, `VISUALIZADOR_PIPELINE_SCRIPT`, `VISUALIZADOR_EVALUATION_SCRIPT` y `VISUALIZADOR_SCORE_SCRIPT`. Las listas de carpetas usan el separador de rutas del sistema (`:` en Linux/macOS).
