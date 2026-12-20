"""python -m unittest discover -s training/colab -p test_colab.py"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_notebook
from corpus import load, norm, number, question, validate
from train import assess


class TrainingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train, cls.valid = load()

    def test_split_and_grading(self):
        self.assertEqual(len(self.train), 1000)
        self.assertEqual(len({norm(question(r)) for r in self.train}), 737)
        self.assertEqual(len(self.valid), 76)
        self.assertEqual(len({r["id"].split(".")[0] for r in self.train if r["task"] == "solve"}), 64)
        for row in self.valid:
            self.assertTrue(assess(row, row["messages"][2]["content"])[0])
        row = next(r for r in self.valid if r["id"] == "T01.15")
        self.assertEqual(
            assess(row, '{"durum":"cozuldu","cevap":130,"aciklama":"test"}')[:2], (False, True)
        )
        self.assertEqual(
            assess(row, '{"durum":"cozuldu","cevap":"131","aciklama":"x"}')[:2], (False, False)
        )
        self.assertEqual(number("0,25"), number("2/8"))
        for text in ("3+4", "5/0", "NaN", ""):
            with self.assertRaises((ValueError, ZeroDivisionError)):
                number(text)

    def test_pair_consistency(self):
        pairs = {}
        for r in self.train:
            if r["id"].startswith("cift-"):
                pairs.setdefault(r["group"], []).append(r)
        self.assertEqual(len(pairs), 215)
        for a, b in pairs.values():
            self.assertEqual(question(a), question(b))
            self.assertNotEqual(a["messages"][2], b["messages"][2])
            first, second = [json.loads(r["messages"][1]["content"]) for r in (a, b)]
            self.assertNotEqual(first["seçilen_yanlış"], second["seçilen_yanlış"])
            if a["task"] == "repair":
                self.assertEqual(first["diğer_yanlış"], second["seçilen_yanlış"])
            else:
                self.assertNotIn("doğru", first)
                self.assertNotIn("diğer_yanlış", second)

    def test_block_bad_support(self):
        row = next(r for r in self.valid if r["task"] == "repair")
        bad = json.loads(json.dumps(row))
        reply = json.loads(bad["messages"][2]["content"])
        reply["hint"] = "Cevabın 5 olduğunu biliyor musun?"
        bad["messages"][2]["content"] = json.dumps(reply)
        with self.assertRaises(ValueError):
            validate(bad)

    def test_extracted_notebook(self):
        nb = json.loads((HERE / build_notebook.NAME).read_text("utf8"))
        self.assertEqual(nb, build_notebook.notebook(), "build_notebook.py dosyasını yeniden çalıştır")
        code = []
        for c in nb["cells"]:
            if c["cell_type"] != "code":
                continue
            self.assertEqual(c["outputs"], [])
            text = "".join(c["source"])
            if text.startswith("%%writefile "):
                name, src = text.split("\n", 1)
                target = Path(name.split()[1])
                self.assertEqual(src.strip(), (HERE / target).read_text("utf8").strip())
                code.append(f"Path({target.name!r}).write_text({src!r}, encoding='utf8')")
            else:
                text = text.replace('PROFIL = "pilot"', 'PROFIL = "kontrol"')
                text = text.replace(
                    'ROOT=Path("/content") if Path("/content").is_dir() else Path.cwd()', "ROOT=Path.cwd()"
                )
                code.append(text)
        with tempfile.TemporaryDirectory() as td:
            entry = Path(td) / "check.py"
            entry.write_text("\n".join(code), encoding="utf8")
            subprocess.run([sys.executable, "-B", "-X", "utf8", str(entry)], cwd=td, check=True)
            [work] = Path(td).glob("payda_*")
            for f in ("seed.jsonl", "valid.jsonl"):
                self.assertEqual((work / f).read_bytes(), (HERE / f).read_bytes())


if __name__ == "__main__":
    unittest.main()
