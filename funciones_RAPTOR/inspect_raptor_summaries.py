#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import os
import pickle
import sys
import types
from pathlib import Path
from typing import Any

from configuracion.config import CARPETA_RAPTOR_EXTERNO

RAPTOR_DIR = CARPETA_RAPTOR_EXTERNO

os.environ.setdefault("NUMBA_DISABLE_JIT", "1")

if str(RAPTOR_DIR) not in sys.path:
    sys.path.insert(0, str(RAPTOR_DIR))


# Registra clases necesarias para pickle.
def register_raptor_tree_structures() -> None:
    """Load only RAPTOR tree classes needed by pickle, without RAPTOR's heavy imports."""
    package = types.ModuleType("raptor")
    package.__path__ = [str(RAPTOR_DIR / "raptor")]
    sys.modules.setdefault("raptor", package)

    module_name = "raptor.tree_structures"
    if module_name in sys.modules:
        return

    module_path = RAPTOR_DIR / "raptor" / "tree_structures.py"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load RAPTOR tree structures from {module_path}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)


# Carga el arbol RAPTOR.
def load_tree(path: Path) -> Any:
    register_raptor_tree_structures()
    with path.open("rb") as file:
        return pickle.load(file)


# Itera capas del arbol.
def iter_layers(tree: Any, *, selected_layer: int | None, include_leaves: bool):
    layer_to_nodes = getattr(tree, "layer_to_nodes", None)
    if not isinstance(layer_to_nodes, dict):
        raise ValueError("The pickle does not look like a RAPTOR Tree: missing layer_to_nodes.")

    for layer in sorted(layer_to_nodes):
        if selected_layer is not None and layer != selected_layer:
            continue
        if layer == 0 and not include_leaves and selected_layer is None:
            continue
        yield layer, layer_to_nodes[layer]


# Convierte nodo a registro.
def node_record(layer: int, node: Any) -> dict[str, Any]:
    text = str(getattr(node, "text", ""))
    children = sorted(getattr(node, "children", set()) or [])
    return {
        "layer": layer,
        "index": getattr(node, "index", None),
        "children": children,
        "text_chars": len(text),
        "text": text,
    }

