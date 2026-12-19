import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import server


class RunnerTest(unittest.TestCase):
    def test_pipeline_uses_source_filename(self):
        cmd = server.build_pipeline_cmd({"libros": ["pinocho"], "pipeline": "hechos"})
        self.assertEqual(cmd[2:], ["pinocho.txt", "--pipeline", "hechos"])
        with self.assertRaises(ValueError):
            server.build_pipeline_cmd({"libros": ["../pinocho"]})

    def test_combined_evaluation_uses_separate_inputs(self):
        schema = server.get_pipeline_schema()
        fields = [p for section in schema["eval_tools"][0]["param_sections"] for p in section["params"]]
        modes = {group: [p["flag_value"] for p in fields if p.get("group") == group]
                 for group in ("modos_factuales", "modos_argumentales")}
        self.assertEqual(modes["modos_factuales"], [
            "factual_text_only", "factual_triplets", "rlm_dynamic_text", "rlm_dynamic_triplets"])
        self.assertEqual(modes["modos_argumentales"], ["raptor_topk", "raptor_all", "text_only"])
        with TemporaryDirectory() as tmp, patch.object(server, "SALIDAS_FACTUAL", Path(tmp) / "factual"):
            local = server.SALIDAS_FACTUAL / "pinocho" / "hechos_LLM.jsonl"
            local.parent.mkdir(parents=True)
            local.touch()
            params = dict(modes, libro="pinocho", tipo="todo", desde=6, hasta=6, api_key="private")
            cmd = server.build_evaluar_cmd(params)
            self.assertNotIn("private", cmd)
            self.assertEqual(cmd[cmd.index("--tripletas") + 1], str(local))
            for flag, branch in (("--errores", "factual"), ("--errores-argumentales", "argumental")):
                folder = Path(cmd[cmd.index(flag) + 1])
                self.assertEqual(folder.parent.parent.name, branch)
                self.assertTrue((folder / "cap6_errores.txt").exists())
            with self.assertRaises(ValueError):
                server.build_evaluar_cmd(dict(params, modos_factuales=[]))

    def test_score_counts_unmatched_detection(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "evaluation.jsonl"
            path.write_text(json.dumps({"pass_name": "factual_text_only", "chapter": 2,
                                        "expected_changes": [], "result": {"incoherences": [{"description": "extra"}]}}))
            cmd = server.build_score_cmd({"evaluacion": str(path), "json_output": True})
            result = json.loads(subprocess.check_output(cmd))
            self.assertEqual(result["passes"]["factual_text_only"]["fp"], 1)

    def test_import_previews_without_writing_and_never_replaces(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(server, "CARPETA_LIBROS", root / "books"), \
                 patch.object(server, "SALIDAS_FACTUAL", root / "facts"), \
                 patch.object(server, "SALIDAS_ARGUMENTAL", root / "plot"):
                params = {"libro": "mi_novela", "text": "Capítulo I\nLuz.\nCapítulo II\nSombra."}
                self.assertEqual(server.import_book(params, True)["count"], 2)
                self.assertEqual(list(root.iterdir()), [])
                server.import_book(params, False)
                self.assertEqual(server.discover_books()[0]["chapters_count"], 2)
                with self.assertRaises(ValueError):
                    server.import_book(dict(params, text="Otra historia"), False)
                self.assertEqual((root / "books/mi_novela.txt").read_text(), params["text"])
                with self.assertRaises(ValueError):
                    server.import_book(dict(params, libro="../escape"), False)

    def test_preview_distinguishes_outputs_and_optional_prompts(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "demo.jsonl"
            output.touch()
            params = dict(libro="demo", tipo="factual", salida_factual=output)
            plan = server.preview_job("evaluar", params)
            self.assertEqual([(f["exists"], f["log"]) for f in plan["files"]],
                             [(True, False), (False, True)])
            self.assertFalse(output.with_suffix("").exists())

    def test_new_provider_does_not_inherit_configured_key(self):
        with patch.object(server.config, "DEFAULT_API_KEY", "private"):
            url, key = server.connection({"base_url": "https://example.org/v1/"})
            self.assertEqual((url, key), ("https://example.org/v1", "EMPTY"))
            with self.assertRaises(ValueError):
                server.connection({"base_url": "http://example.org", "api_key": "private"})

    def test_selected_changes_are_scoped_to_the_book_and_branch(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(server, "SALIDAS_FACTUAL", root / "factual"), \
                 patch.object(server, "SALIDAS_ARGUMENTAL", root / "argumental"):
                for branch, name in (("factual", "counterfactuals"), ("argumental", "counterfactuals_argumentales")):
                    folder = root / branch / "demo"
                    folder.mkdir(parents=True)
                    (folder / f"{name}.jsonl").write_text(
                        json.dumps({"cf_id": branch}) + "\n" + json.dumps({"cf_id": "extra"}) + "\n")
                    params = dict(libros=["demo"], pipeline=f"aplicar_counterfactuals_{branch}es", seleccion=[branch])
                    path, rows = server.selected_changes(params)
                    self.assertEqual(rows, [{"cf_id": branch}])
                    self.assertEqual(path.parent, folder)
                    self.assertFalse(path.exists())
                    with self.assertRaises(ValueError):
                        server.selected_changes(dict(params, seleccion=["unknown"]))
