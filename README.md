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

Con el entorno preparado, abre [el visualizador](http://127.0.0.1:5555) si ya está activo. Para iniciarlo y abrir el navegador desde el proyecto usa `python3 visualizador/server.py --open`. Este mismo comando sirve como destino de un acceso directo. Mantén el servidor en localhost y carga solo árboles RAPTOR de confianza.

En la esquina superior derecha, el selector de idioma permite alternar entre español e inglés sin recargar la página ni perder la selección. El navegador recuerda la preferencia. El idioma de la interfaz no cambia el texto de las novelas, las respuestas del modelo ni los registros técnicos.

1. En **Añadir novela**, selecciona un TXT en UTF-8 y revisa el identificador y el número de capítulos. Se reconocen encabezados como `Capítulo 1` o `CHAPTER IV`. Si no se encuentran al menos dos encabezados, se importa un solo capítulo. Se guarda una copia en `configuracion/libros/` y los capítulos en `salidas/factual/<libro>/capitulos/`. El original se conserva y los identificadores repetidos se rechazan.
2. En **Modelo**, indica la URL base de una API compatible con OpenAI y la clave si corresponde. **Consultar modelos** consulta `/models`. También puedes introducir el ID a mano. La selección se comparte entre el pipeline y la evaluación mientras la página siga abierta. Al cambiar la URL se borra la clave introducida. Comprueba el proveedor antes de enviarle texto de la novela.
3. En **Preparar**, elige una novela y el tipo de prueba. El primer paso anota hechos o resume la historia. El segundo propone cambios. En el tercero, compara cada propuesta con el original, marca las que quieras probar y crea una copia. La selección se guarda en `seleccion_visualizador.jsonl` dentro de la carpeta de trabajo de esa novela y rama. También puedes usar un archivo revisado o, para datos y personajes, aplicar las propuestas automáticamente. Antes de ejecutar, revisa qué archivos se crearán o sustituirán. Los registros y textos enviados al modelo son opcionales.
4. En **Evaluar**, elige datos, trama o ambas opciones. Al entrar desde **Evaluar la copia** se propone el primer capítulo con cambios. Por defecto se analiza un solo capítulo mediante lectura del texto anterior. Puedes ampliar el intervalo y comparar varios métodos. Los métodos basados en resúmenes necesitan el árbol del capítulo anterior. Al terminar, abre el capítulo en el lector. **Medir los aciertos** compara los avisos con los cambios de datos conocidos. Comprueba si se usan resultados históricos. El emparejamiento automático puede diferir de la revisión semántica de la memoria.
5. En **Datos** puedes consultar capítulos, cambios, hechos, detecciones, árboles y el grafo. Se usan primero los artefactos de `salidas/` y se completan los que falten con `dataset_QWEN/`. El lector incorpora detecciones de `resultados_TFG/`. El grafo carga D3 desde Internet.

| Rama | Modos disponibles |
| --- | --- |
| Factual | `factual_text_only`, `factual_triplets`, `rlm_dynamic_text`, `rlm_dynamic_triplets` |
| Argumental | `raptor_topk`, `raptor_all`, `text_only` |

Las evaluaciones escriben por defecto en `salidas/factual/<libro>/evaluacion/{factual,argumental}.jsonl`. **Repetir una ejecución sustituye la salida anterior.** Elige otra ruta para conservarla. Detener un proceso puede dejar resultados parciales.

Las rutas se configuran con `CARPETA_LIBROS`, `CARPETA_SALIDAS`, `CARPETA_SALIDAS_FACTUAL` y `CARPETA_SALIDAS_ARGUMENTAL`. Para añadir resultados al lector usa `VISUALIZADOR_EVALUACION_DIRS` con rutas separadas por `:` en Linux. El puerto se cambia con `--port`.

Pruebas locales sin llamadas al LLM:

```bash
python3 -m unittest discover -s visualizador
```
