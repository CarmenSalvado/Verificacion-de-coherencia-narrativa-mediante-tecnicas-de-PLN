from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from BD.base_factual import (
    build_raptor_node_documents,
    connect_to_mongodb,
    normalize_collection_component,
)
from configuracion.config import (
    MONGO_COLECCION_LIBROS,
    MONGO_DATABASE,
    MONGO_URI,
    RAPTOR_EMBEDDING_MODEL_NAME,
)
from funciones_RAPTOR.inspect_raptor_summaries import load_tree


# Convierte el arbol RAPTOR a documentos.
def resumenes_desde_arbol(
    tree: Any,
    nombre_libro: str,
    ruta_arbol: Path,
    hasta_capitulo: int | None = None,
) -> dict[str, Any]:
    bateria = f"hasta_cap{hasta_capitulo}" if hasta_capitulo is not None else "completo"
    clave_arbol = f"{nombre_libro}_{bateria}" if hasta_capitulo is not None else nombre_libro
    documentos = build_raptor_node_documents(
        tree,
        book_key=clave_arbol,
        embedding_model=RAPTOR_EMBEDDING_MODEL_NAME,
        source_path=str(ruta_arbol),
    )
    nodos = list(documentos.values())
    resumenes = {
        "tree_id": f"{normalize_collection_component(clave_arbol)}:raptor",
        "bateria": bateria,
        "nombre_libro": nombre_libro,
        "ruta_pkl": str(ruta_arbol),
        "nodos": nodos,
        "resumenes": [nodo for nodo in nodos if nodo.get("kind") == "summary"],
        "chunks": [nodo for nodo in nodos if nodo.get("kind") == "chunk"],
    }
    if hasta_capitulo is not None:
        resumenes["hasta_capitulo"] = hasta_capitulo
        resumenes["capitulos_incluidos"] = list(range(1, hasta_capitulo + 1))
    return resumenes


# Guarda resumenes en MongoDB.
def guardar_resumenes_libro(
    nombre_libro: str,
    ruta_arbol: Path,
    *,
    hasta_capitulo: int | None = None,
    mongo_uri: str = MONGO_URI,
    database_name: str = MONGO_DATABASE,
    collection_name: str = MONGO_COLECCION_LIBROS,
) -> int:
    """Guarda los resumenes RAPTOR en el documento MongoDB del libro."""
    tree = load_tree(ruta_arbol)
    # Prepara nodos y resumenes.
    resumenes = resumenes_desde_arbol(
        tree,
        nombre_libro=nombre_libro,
        ruta_arbol=ruta_arbol,
        hasta_capitulo=hasta_capitulo,
    )
    campo_resumenes = (
        f"resumenes_incrementales.hasta_cap{hasta_capitulo}"
        if hasta_capitulo is not None
        else "resumenes"
    )
    client = None

    try:
        # Actualiza el documento del libro.
        client, collection = connect_to_mongodb(
            mongo_uri=mongo_uri,
            database_name=database_name,
            collection_name=collection_name,
            unique_field="nombre_libro",
        )
        collection.update_one(
            {"nombre_libro": nombre_libro},
            {
                "$set": {
                    "nombre_libro": nombre_libro,
                    campo_resumenes: resumenes,
                    "actualizado_en": datetime.now(timezone.utc),
                },
                "$setOnInsert": {"hechos": {}},
            },
            upsert=True,
        )
        return 1
    finally:
        if client is not None:
            client.close()
