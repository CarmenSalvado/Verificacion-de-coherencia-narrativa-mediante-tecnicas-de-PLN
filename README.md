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
Asimismo, en el directorio \path{/externos} se incluye el código de RAPTOR utilizado como dependencia externa para la generación de resúmenes jerárquicos. Dicho código no forma parte de la contribución propia de este trabajo y se mantiene separado del resto del proyecto para diferenciarlo del código desarrollado específicamente para esta memoria.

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
