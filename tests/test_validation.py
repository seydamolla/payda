import unittest

CTX = {"sources": {"s1": "Ece 5 kg elma aldı."}, "goal": "Toplama", "protected": ["5 kg"]}
DATA = dict(subject="Matematik", title="Pazar", instruction="Soruyu çöz.",
            adapted_text=CTX["sources"]["s1"],
            questions=[dict(id="q1", source_id="s1", skill="Toplama", prompt="5 + 2 = ?")],
            answers={"q1": "7"})


class Checks(unittest.TestCase):
    def test_all_exports_reject_stale(self):
        from backend.output.gate import export, fingerprint
        items = [(DATA, CTX, 1)]
        digest = fingerprint(items)
        for kind in ["student_pdf", "board", "teacher_key"]:
            for state in [(3, 2, digest, 0), (2, None, None, 0), (2, 2, digest, 1)]:
                with self.assertRaises(PermissionError):
                    export(kind, items, requested=2, read_state=lambda: state)
            self.assertTrue(export(kind, items, requested=2, read_state=lambda: (2,2,digest,0)))
            states = iter([(2,2,digest,0), (3,2,digest,0)])
            with self.assertRaises(PermissionError):
                export(kind, items, requested=2, read_state=lambda: next(states))
    def test_unsupported_and_disclosed_math(self):
        from backend.quality.validator import validate
        for prompt, expected in [("5 + 2 * 4 = ?", "REVIEW"), ("5 + 2 = 7 kaçtır?", "BLOCKED"),
                                 ("5 + 2 = 8 kaçtır?", "BLOCKED")]:
            data = DATA | {"questions": [DATA["questions"][0] | {"prompt": prompt}]}
            self.assertEqual(validate(data, CTX).status, expected, prompt)

    def test_unrelated_answer(self):
        from backend.quality.validator import validate
        data = DATA | {"questions": [DATA["questions"][0] | {"prompt": "Kim elma aldı?"}],
                       "answers": {"q1": "Mars gezegeni kırmızıdır."}}
        self.assertEqual(validate(data, CTX).status, "REVIEW")

    def test_schema(self):
        from backend.quality.validator import validate
        for bad in ["{", {}, DATA | {"approved": True}, DATA | {"title": " "},
                    DATA | {"title": "a"*121}, DATA | {"subject": "a"*81}]:
            report = validate(bad, CTX)
            self.assertEqual(report.status, "BLOCKED")
            self.assertTrue(report.feedback()[0]["suggestion"])

    def test_key_and_references(self):
        from backend.quality.validator import validate
        q = DATA["questions"][0]
        for change in [dict(answers={}), dict(questions=[q,q]), dict(questions=[q | {"source_id":"bad"}]),
                       dict(questions=[q | {"hint":"Sonuç 7 olur."}]), dict(title="Cevap anahtarı: 7")]:
            self.assertEqual(validate(DATA | change, CTX).status, "BLOCKED", change)

    def test_support(self):
        from backend.quality.validator import validate
        report = validate(DATA, CTX | {"supports":["steps"]})
        self.assertEqual(report.status, "REVIEW")
        self.assertTrue(report.feedback())

    def test_gate(self):
        from backend.output.gate import export, fingerprint
        items = [(DATA, CTX, 1)]
        token = fingerprint(items)
        def run(plan, read):
            return export("board", plan, requested=2, read_state=read)
        self.assertNotIn("answers", run(items, lambda: (2,2,token,0))[0])
        for state in [(2,None,token,0),(3,2,token,0),(2,2,token,1),(2,2,None,0)]:
            with self.assertRaises(PermissionError):
                run(items, lambda: state)
        with self.assertRaises(PermissionError):
            run([(DATA,CTX,2)], lambda: (2,2,token,0))
        states = iter([(2,2,token,0),(3,2,token,0)])
        with self.assertRaises(PermissionError):
            run(items, lambda: next(states))
        bad = [(DATA | {"answers":{}},CTX,1)]
        with self.assertRaises(PermissionError):
            run(bad, lambda: (2,2,fingerprint(bad),0))
