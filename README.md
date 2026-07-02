# TFG USC - Coherencia narrativa con LLMs

Pipeline experimental para generar datasets con errores narrativos a partir de novelas y evaluar la deteccion de incoherencias con LLMs por API o en local.

## Instalacion

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Configura el backend OpenAI-compatible:

```bash
export OPENAI_BASE_URL="http://localhost:8000/v1"   # o URL de API externa
export OPENAI_API_KEY="EMPTY"                       # o tu API key
```

Las novelas se leen desde `configuracion/libros/`. Los resultados se guardan en `salidas/`.

## Generacion del dataset

Fases a partir de una novela:

1. Dividir la novela en capitulos.
2. Extraer hechos factuales como tripletas.
3. Generar candidatos factuales y filtrarlos.
4. Aplicar los cambios factuales filtrados al texto.
5. Construir resumenes RAPTOR para errores argumentales.
6. Generar candidatos de errores argumentales.
7. Filtrar los candidatos argumentales y aplicarlos.

Comandos:

```bash
# 1. Extraer hechos
python ejecutar_pipeline.py pinocho.txt --pipeline hechos

# 2. Generar candidatos factuales
python ejecutar_pipeline.py pinocho.txt --pipeline counterfactuals_factuales

# 3. Construir RAPTOR incremental
python ejecutar_pipeline.py pinocho.txt --pipeline raptor

# 4. Generar errores argumentales
python ejecutar_pipeline.py pinocho.txt --pipeline counterfactuals_argumentales
```

Aplicar JSONL filtrados:

```bash
python ejecutar_pipeline.py pinocho.txt \
  --pipeline aplicar_counterfactuals_factuales \
  --counterfactuals-factuales-filtrados salidas/factual/pinocho/counterfactuals_filtrados.jsonl

python ejecutar_pipeline.py pinocho.txt \
  --pipeline aplicar_counterfactuals_argumentales \
  --counterfactuals-argumentales-filtrados salidas/argumental/pinocho/counterfactuals_argumentales_filtrados.jsonl
```

Sin indicar libro, usa los definidos en `LIBROS_ACTUALES`.

## Deteccion de errores

Ejecuta el detector/evaluador sobre los capitulos originales y alterados:

```bash
# Deteccion factual y argumental
python evaluacion/evaluar_incoherencias.py --libro pinocho --tipo todo

# Solo factual
python evaluacion/evaluar_incoherencias.py --libro pinocho --tipo factual

# Solo argumental
python evaluacion/evaluar_incoherencias.py --libro pinocho --tipo argumental
```

Ejemplo usando un modelo/API concreta:

```bash
python evaluacion/evaluar_incoherencias.py \
  --libro pinocho \
  --tipo todo \
  --base-url "$OPENAI_BASE_URL" \
  --api-key "$OPENAI_API_KEY" \
  --modelo "Qwen/Qwen2.5-14B-Instruct"
```

