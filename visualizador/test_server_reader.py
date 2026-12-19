import unittest
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from server import (
    _find_text_span,
    _reader_eval_detections,
    get_counterfactuals,
    get_raptor_batteries,
    get_raptor_snapshot,
    get_reader_chapter,
)


class ReaderMatchingTest(unittest.TestCase):
    def test_ignores_quote_style_and_whitespace(self):
        text = 'Antes.\n“’Tis the voice of the Lobster; I heard him declare,\n“You have baked me too brown.” Después.'
        needle = "‘Tis the voice of the Lobster; I heard him declare, ‘You have baked me too brown.’"
        span = _find_text_span(text, needle)
        self.assertEqual(text[span["start"]:span["end"]], 'Tis the voice of the Lobster; I heard him declare,\n“You have baked me too brown.')

    def test_uses_chunk_offset_for_repeated_text(self):
        text = "repeated text ... repeated text"
        self.assertEqual(_find_text_span(text, "repeated text", 20)["start"], 18)

    def test_accepts_plain_text_corrections(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "evaluation.jsonl"
            path.write_text('{"chapter":1,"result":{"incoherences":[{"evidence_current":"wrong","correction":"right"}]}}\n', encoding="utf-8")
            with patch("server._reader_eval_paths", return_value=[path]):
                detection = _reader_eval_detections("book", 1, "This is wrong.")[0]
            self.assertEqual((detection["correction"], detection["span"]), ("right", {"start": 8, "end": 13}))

    def test_reconstructs_missing_counterfactual_chapter(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            book = root / "factual" / "book"
            (book / "capitulos").mkdir(parents=True)
            (book / "capitulos" / "cap1.txt").write_text("Alice follows the rabbit.", encoding="utf-8")
            (book / "reemplazos.jsonl").write_text(
                '{"chapter":1,"changes":[{"cf_id":"cf1","patch":{"char_start":18,"char_end":24,"original_text":"rabbit","modified_text":"dragon"}}]}\n',
                encoding="utf-8",
            )
            with patch("server.SALIDAS_FACTUAL", root / "factual"), patch("server.SALIDAS_ARGUMENTAL", root / "argumental"), patch("server._reader_eval_paths", return_value=[]):
                data = get_reader_chapter("book", 1)
            self.assertEqual((data["source"], data["text"], data["changes"][0]["span"]), ("counterfactual", "Alice follows the dragon.", {"start": 18, "end": 24}))


class CounterfactualsTest(unittest.TestCase):
    def test_combines_and_labels_factual_and_argumental(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            factual = root / "factual" / "book"
            argumental = root / "argumental" / "book"
            factual.mkdir(parents=True)
            argumental.mkdir(parents=True)
            (factual / "counterfactuals.jsonl").write_text('{"cf_id":"f1"}\n', encoding="utf-8")
            (argumental / "counterfactuals_argumentales_filtrados.jsonl").write_text('{"cf_id":"a1"}\n', encoding="utf-8")

            with patch("server.SALIDAS_FACTUAL", root / "factual"), patch("server.SALIDAS_ARGUMENTAL", root / "argumental"):
                self.assertEqual(
                    [(cf["cf_id"], cf["evaluation_type"]) for cf in get_counterfactuals("book")],
                    [("f1", "factual"), ("a1", "argumental")],
                )


class RaptorReaderTest(unittest.TestCase):
    def test_discovers_and_serializes_snapshot(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "argumental"
            folder = root / "book" / "raptor_incremental" / "hasta_cap3"
            folder.mkdir(parents=True)
            (folder / "book.pkl").write_bytes(b"trusted pickle placeholder")
            leaf = SimpleNamespace(index=1, text="Source", children=set())
            summary = SimpleNamespace(index=2, text="Summary", children={1})
            tree = SimpleNamespace(layer_to_nodes={0: [leaf], 1: [summary]})
            with patch("server.SALIDAS_ARGUMENTAL", root), patch("server._load_raptor_tree", return_value=tree):
                self.assertEqual(get_raptor_batteries("book")[0]["chapter"], 3)
                data = get_raptor_snapshot("book", 3)
            self.assertEqual((data["roots"], data["nodes"][1]["children"]), ([2], [1]))


if __name__ == "__main__":
    unittest.main()
