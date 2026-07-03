
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from configuracion.config import MONGO_SERVER_SELECTION_TIMEOUT_MS

if TYPE_CHECKING:
    from pymongo import MongoClient
    from pymongo.collection import Collection



# Esquema esperado por sujeto.
EXPECTED_DOCUMENT_SCHEMA = {
    "sujeto": "Ana",
    "estado_actual": {
        "vive_en": {
            "valor": "Lisboa",
            "tipo": "place",
            "capitulo": 2,
            "etiqueta_capitulo": "CHAPTER II",
            "texto_relacion": "vive en",
            "evidence": "Ana lives in Lisbon.",
        }
    },
    "historial": {
        "vive_en": [
            {
                "valor": "Madrid",
                "tipo": "place",
                "capitulo": 1,
                "etiqueta_capitulo": "CHAPTER I",
                "texto_relacion": "vive en",
                "evidence": "Ana lived in Madrid.",
            },
            {
                "valor": "Lisboa",
                "tipo": "place",
                "capitulo": 2,
                "etiqueta_capitulo": "CHAPTER II",
                "texto_relacion": "vive en",
                "evidence": "Ana lives in Lisbon.",
            },
        ]
    },
}


# Esquema esperado por capitulo.
EXPECTED_CHAPTER_DOCUMENT_SCHEMA = {
    "capitulo": 2,
    "etiqueta_capitulo": "CHAPTER II",
    "entidades": [
        {
            "sujeto": "Ana",
            "hechos": [
                {
                    "relacion": "vive_en",
                    "valor": "Lisboa",
                    "tipo": "place",
                    "evidence": "Ana lives in Lisbon.",
                }
            ],
        },
        {
            "sujeto": "Luis",
            "hechos": [
                {
                    "relacion": "trabaja_en",
                    "valor": "Compañía de Indias",
                    "tipo": "social_relation",
                    "evidence": "Luis works at the East India Company.",
                }
            ],
        },
    ],
}


# Modo canonico de guardado.
CANON_DOCUMENT_MODE = "ambos"
VALID_DOCUMENT_MODES = {CANON_DOCUMENT_MODE}


# Conecta a MongoDB.
def connect_to_mongodb(
    mongo_uri: str,
    database_name: str,
    collection_name: str,
    unique_field: str = "sujeto",
    server_selection_timeout_ms: int = MONGO_SERVER_SELECTION_TIMEOUT_MS,
) -> tuple[MongoClient, Collection]:
    try:
        from pymongo import MongoClient as PyMongoClient
        from pymongo.errors import ConnectionFailure, PyMongoError
    except ModuleNotFoundError as error:
        raise RuntimeError(
            "pymongo is not installed. Install requirements.txt before using MongoDB."
        ) from error

    client = None

    try:
        client = PyMongoClient(
            mongo_uri,
            serverSelectionTimeoutMS=server_selection_timeout_ms,
        )
        client.admin.command("ping")
        collection = client[database_name][collection_name]
        collection.create_index(unique_field, unique=True)
    except ConnectionFailure as error:
        if client is not None:
            client.close()
        raise RuntimeError(f"Could not connect to MongoDB: {error}") from error
    except PyMongoError as error:
        if client is not None:
            client.close()
        raise RuntimeError(f"MongoDB error: {error}") from error

    return client, collection


# Guarda hechos y counterfactuals del libro.
def guardar_hechos_libro(
    nombre_libro: str,
    tripletas: list[dict[str, Any]],
    counterfactuals: list[dict[str, Any]],
    mongo_uri: str,
    database_name: str,
    collection_name: str,
) -> int:
    documentos = build_canon_document_sets(tripletas, CANON_DOCUMENT_MODE)
    # Documento principal de hechos.
    documento_hechos = {
        "tripletas": [dict(tripleta) for tripleta in tripletas],
        "por_sujeto": list(documentos["sujetos"].values()),
        "por_capitulo": list(documentos["capitulos"].values()),
        "counterfactuals": prepare_counterfactuals(counterfactuals),
    }
    client = None

    try:
        # Hace upsert del libro.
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
                    "hechos": documento_hechos,
                    "actualizado_en": datetime.now(timezone.utc),
                },
                "$setOnInsert": {"resumenes": {}},
            },
            upsert=True,
        )
        return 1
    finally:
        if client is not None:
            client.close()


def cargar_documento_libro(
    nombre_libro: str,
    mongo_uri: str,
    database_name: str,
    collection_name: str,
) -> dict[str, Any]:
    client = None
    try:
        client, collection = connect_to_mongodb(
            mongo_uri=mongo_uri,
            database_name=database_name,
            collection_name=collection_name,
            unique_field="nombre_libro",
        )
        documento = collection.find_one({"nombre_libro": nombre_libro})
    finally:
        if client is not None:
            client.close()

    if not documento:
        raise ValueError(f"No existe documento MongoDB para el libro {nombre_libro!r}.")
    return documento


# Prepara counterfactuals para guardar.
def prepare_counterfactuals(counterfactuals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    prepared = []

    for counterfactual in counterfactuals:
        cleaned = dict(counterfactual)
        cleaned.pop("occurrence", None)
        prepared.append(cleaned)

    return prepared


# Valida campos minimos.
def validate_triplet(triplet: dict[str, Any], index: int) -> None:
    required_fields = {"sujeto", "relacion", "objeto"}
    missing_fields = required_fields - triplet.keys()

    if missing_fields:
        missing_list = ", ".join(sorted(missing_fields))
        raise ValueError(f"Triplet at index {index} is missing fields: {missing_list}")

    if not isinstance(triplet.get("capitulo"), int):
        raise ValueError(f"Triplet at index {index} has an invalid chapter value.")

    for field_name in ("sujeto", "relacion", "objeto"):
        if not isinstance(triplet[field_name], str) or not triplet[field_name].strip():
            raise ValueError(
                f"Triplet at index {index} has an invalid '{field_name}' value."
            )

# Normaliza nombres de relacion.
def normalize_relation_key(relation: str) -> str:
    normalized = unicodedata.normalize("NFKD", relation)
    normalized = normalized.encode("ascii", "ignore").decode("ascii")
    normalized = normalized.lower().strip()
    normalized = re.sub(r"[^a-z0-9]+", "_", normalized)
    normalized = re.sub(r"_+", "_", normalized).strip("_")
    return normalized or "unknown_relation"


# Normaliza nombres de coleccion.
def normalize_collection_component(value: str) -> str:
    normalized = normalize_relation_key(value)
    return normalized if normalized != "unknown_relation" else "book"


# Normaliza una tripleta.
def normalize_triplet(triplet: dict[str, Any]) -> dict[str, Any]:
    normalized_triplet = dict(triplet)
    required = (
        "subject",
        "relation",
        "object",
        "type",
        "evidence",
        "chapter",
        "chapter_label",
    )
    missing = [
        field
        for field in required
        if field not in normalized_triplet
        or normalized_triplet[field] is None
        or normalized_triplet[field] == ""
    ]
    if missing:
        raise ValueError(f"Triplet must use current schema. Missing: {', '.join(missing)}")

    normalized_triplet["sujeto"] = normalized_triplet["subject"]
    normalized_triplet["relacion"] = normalized_triplet["relation"]
    normalized_triplet["objeto"] = normalized_triplet["object"]
    normalized_triplet["tipo"] = normalized_triplet["type"]
    normalized_triplet["capitulo"] = int(normalized_triplet["chapter"])
    normalized_triplet["etiqueta_capitulo"] = normalized_triplet["chapter_label"]

    relation_text = normalized_triplet["relacion"].strip()
    normalized_triplet["texto_relacion"] = relation_text
    normalized_triplet["relacion"] = normalize_relation_key(relation_text)

    return normalized_triplet


# Ordena por capitulo.
def sort_triplets_by_chapter(
    triplets: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    indexed_triplets = list(enumerate(triplets))
    indexed_triplets.sort(key=lambda item: (item[1]["capitulo"], item[0]))
    return [triplet for _, triplet in indexed_triplets]


# Valida el modo de documento.
def validate_document_mode(document_mode: str) -> str:
    normalized_mode = document_mode.strip().lower()

    if normalized_mode not in VALID_DOCUMENT_MODES:
        raise ValueError(
            f"Invalid document mode '{document_mode}'. Expected: {CANON_DOCUMENT_MODE}."
        )

    return normalized_mode


# Prepara tripletas para guardar.
def prepare_triplets(triplets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized_triplets = []

    for index, triplet in enumerate(triplets):
        normalized_triplet = normalize_triplet(triplet)
        validate_triplet(normalized_triplet, index)
        normalized_triplets.append(normalized_triplet)

    return sort_triplets_by_chapter(normalized_triplets)


# Crea documento base de sujeto.
def create_subject_document(subject: str) -> dict[str, Any]:
    return {
        "sujeto": subject,
        "estado_actual": {},
        "historial": {},
    }


# Crea entrada de hecho.
def build_fact_entry(triplet: dict[str, Any]) -> dict[str, Any]:
    entry = {
        "valor": triplet["objeto"],
        "capitulo": triplet["capitulo"],
        "etiqueta_capitulo": triplet.get(
            "etiqueta_capitulo",
            f"CHAPTER {triplet['capitulo']}",
        ),
        "texto_relacion": triplet.get("texto_relacion", triplet["relacion"]),
    }

    if triplet.get("evidence"):
        entry["evidence"] = triplet["evidence"]

    if triplet.get("tipo"):
        entry["tipo"] = triplet["tipo"]

    return entry


# Actualiza el estado del sujeto.
def update_subject_document(
    subject_document: dict[str, Any],
    triplet: dict[str, Any],
) -> None:
    relation = triplet["relacion"].strip()
    new_entry = build_fact_entry(triplet)
    current_relation_entry = subject_document["estado_actual"].get(relation)

    # Evita repetir el mismo valor actual.
    if current_relation_entry and current_relation_entry["valor"] == new_entry["valor"]:
        return

    subject_document["estado_actual"][relation] = new_entry
    subject_document["historial"].setdefault(relation, []).append(new_entry)


# Construye documentos por sujeto.
def build_subject_documents(
    triplets: list[dict[str, Any]],
    *,
    prepared: bool = False,
) -> dict[str, dict[str, Any]]:
    subject_documents: dict[str, dict[str, Any]] = {}
    prepared_triplets = triplets if prepared else prepare_triplets(triplets)

    for triplet in prepared_triplets:
        subject = triplet["sujeto"].strip()

        if subject not in subject_documents:
            subject_documents[subject] = create_subject_document(subject)

        update_subject_document(subject_documents[subject], triplet)

    return subject_documents


# Crea documento base de capitulo.
def create_chapter_document(chapter: int, chapter_label: str) -> dict[str, Any]:
    return {
        "capitulo": chapter,
        "etiqueta_capitulo": chapter_label,
        "entidades": [],
    }


# Crea entrada de hecho por capitulo.
def build_chapter_fact_entry(triplet: dict[str, Any]) -> dict[str, Any]:
    entry = {
        "relacion": triplet["relacion"],
        "valor": triplet["objeto"],
    }

    if triplet.get("evidence"):
        entry["evidence"] = triplet["evidence"]

    if triplet.get("tipo"):
        entry["tipo"] = triplet["tipo"]

    return entry


# Construye documentos por capitulo.
def build_chapter_documents(
    triplets: list[dict[str, Any]],
    *,
    prepared: bool = False,
) -> dict[int, dict[str, Any]]:
    chapter_documents: dict[int, dict[str, Any]] = {}
    chapter_entity_indexes: dict[int, dict[str, int]] = {}
    chapter_fact_signatures: dict[int, dict[str, set[tuple[str, str]]]] = {}
    prepared_triplets = triplets if prepared else prepare_triplets(triplets)

    for triplet in prepared_triplets:
        chapter = triplet["capitulo"]
        chapter_label = triplet.get("etiqueta_capitulo", f"CHAPTER {chapter}")

        # Inicializa estructuras del capitulo.
        if chapter not in chapter_documents:
            chapter_documents[chapter] = create_chapter_document(chapter, chapter_label)
            chapter_entity_indexes[chapter] = {}
            chapter_fact_signatures[chapter] = {}

        subject = triplet["sujeto"].strip()
        entity_indexes = chapter_entity_indexes[chapter]
        fact_signatures = chapter_fact_signatures[chapter]

        # Crea entidad si no existe.
        if subject not in entity_indexes:
            chapter_documents[chapter]["entidades"].append(
                {
                    "sujeto": subject,
                    "hechos": [],
                }
            )
            entity_indexes[subject] = len(chapter_documents[chapter]["entidades"]) - 1
            fact_signatures[subject] = set()

        fact_signature = (triplet["relacion"], triplet["objeto"])
        if fact_signature in fact_signatures[subject]:
            continue

        # Agrega hecho no duplicado.
        entity_position = entity_indexes[subject]
        chapter_documents[chapter]["entidades"][entity_position]["hechos"].append(
            build_chapter_fact_entry(triplet)
        )
        fact_signatures[subject].add(fact_signature)

    return chapter_documents


# Construye las vistas canonicas.
def build_canon_document_sets(
    triplets: list[dict[str, Any]],
    document_mode: str,
) -> dict[str, dict[Any, dict[str, Any]]]:
    validate_document_mode(document_mode)
    prepared_triplets = prepare_triplets(triplets)
    document_sets: dict[str, dict[Any, dict[str, Any]]] = {}

    document_sets["sujetos"] = build_subject_documents(
        prepared_triplets,
        prepared=True,
    )
    document_sets["capitulos"] = build_chapter_documents(
        prepared_triplets,
        prepared=True,
    )

    return document_sets


# Crea id estable de nodo RAPTOR.
def raptor_node_id(book_key: str, layer: int, node_index: int) -> str:
    normalized_book_key = normalize_collection_component(book_key)
    return f"{normalized_book_key}:L{layer}:{node_index}"


# Selecciona embedding guardable.
def choose_raptor_embedding(
    embeddings: Any,
    embedding_key: str | None = None,
) -> tuple[str | None, list[float] | None]:
    if embeddings is None:
        return None, None

    selected_key = embedding_key
    selected_embedding = embeddings

    if isinstance(embeddings, dict):
        if embedding_key is not None:
            if embedding_key not in embeddings:
                raise ValueError(
                    f"RAPTOR node does not contain embedding key '{embedding_key}'."
                )
            selected_embedding = embeddings[embedding_key]
        elif len(embeddings) == 1:
            selected_key, selected_embedding = next(iter(embeddings.items()))
        elif "EMB" in embeddings:
            selected_key = "EMB"
            selected_embedding = embeddings["EMB"]
        else:
            available_keys = ", ".join(sorted(str(key) for key in embeddings))
            raise ValueError(
                "RAPTOR node contains several embeddings. Pass --embedding-key. "
                f"Available keys: {available_keys}."
            )

    if hasattr(selected_embedding, "tolist"):
        selected_embedding = selected_embedding.tolist()

    try:
        vector = [float(value) for value in selected_embedding]
    except (TypeError, ValueError) as error:
        raise ValueError("RAPTOR embedding is not a one-dimensional vector.") from error

    return selected_key, vector


# Construye documentos RAPTOR.
def build_raptor_node_documents(
    tree: Any,
    book_key: str,
    *,
    tree_id: str | None = None,
    embedding_key: str | None = None,
    embedding_model: str | None = None,
    source_path: str | None = None,
) -> dict[str, dict[str, Any]]:
    layer_to_nodes = getattr(tree, "layer_to_nodes", None)
    if not isinstance(layer_to_nodes, dict):
        raise ValueError("The RAPTOR tree is missing layer_to_nodes.")

    normalized_book_key = normalize_collection_component(book_key)
    resolved_tree_id = tree_id or f"{normalized_book_key}:raptor"
    documents: dict[str, dict[str, Any]] = {}
    index_to_layer: dict[int, int] = {}
    parent_indexes_by_child: dict[int, list[int]] = {}

    # Mapea cada nodo a su capa.
    for layer, nodes in layer_to_nodes.items():
        for node in nodes:
            try:
                node_index = int(getattr(node, "index"))
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"RAPTOR node in layer {layer} is missing an int index."
                ) from error
            index_to_layer[node_index] = layer

    # RAPTOR guarda children como indices numericos globales; aqui los
    # convertimos a ids estables para poder navegar el arbol desde MongoDB.
    for nodes in layer_to_nodes.values():
        for node in nodes:
            parent_index = int(getattr(node, "index"))
            for child_index in sorted(getattr(node, "children", set()) or []):
                child_index = int(child_index)
                parent_indexes_by_child.setdefault(child_index, []).append(parent_index)

    for layer in sorted(layer_to_nodes):
        for node in layer_to_nodes[layer]:
            node_index = int(getattr(node, "index"))
            text = str(getattr(node, "text", ""))
            # Calcula relaciones entre nodos.
            raw_children = [
                int(child_index)
                for child_index in sorted(getattr(node, "children", set()) or [])
            ]
            raw_parents = sorted(parent_indexes_by_child.get(node_index, []))
            selected_embedding_key, embedding = choose_raptor_embedding(
                getattr(node, "embeddings", None),
                embedding_key=embedding_key,
            )
            node_id = raptor_node_id(normalized_book_key, layer, node_index)
            document = {
                "_id": node_id,
                "node_id": node_id,
                "book_key": normalized_book_key,
                "tree_id": resolved_tree_id,
                "kind": "chunk" if layer == 0 else "summary",
                "layer": layer,
                "node_index": node_index,
                "text": text,
                "text_chars": len(text),
                "children": [
                    raptor_node_id(normalized_book_key, index_to_layer[child], child)
                    for child in raw_children
                    if child in index_to_layer
                ],
                "child_indexes": raw_children,
                "parents": [
                    raptor_node_id(normalized_book_key, index_to_layer[parent], parent)
                    for parent in raw_parents
                    if parent in index_to_layer
                ],
                "parent_indexes": raw_parents,
            }

            if embedding is not None:
                document["embedding"] = embedding
                document["embedding_dim"] = len(embedding)

            if selected_embedding_key is not None:
                document["embedding_key"] = str(selected_embedding_key)

            if embedding_model:
                document["embedding_model"] = embedding_model

            if source_path:
                document["source_path"] = source_path

            documents[node_id] = document

    return documents
