import unittest

from backend.quality.concept_checker import concept_issues
from backend.quality.readability import analyze
from backend.quality.semantic_checker import semantic_issues


class ReadabilityTests(unittest.TestCase):
    def test_atesman_uses_hece_per_word_and_words_per_sentence(self):
        result = analyze('Ali eve gider. Ayşe kitap okur. Ali su içer ve güler.')
        self.assertEqual(result['words'], 11)
        self.assertEqual(result['sentences'], 3)
        self.assertAlmostEqual(result['avg_word_syllables'], 20 / 11, places=2)
        self.assertAlmostEqual(result['avg_sentence_words'], 11 / 3, places=2)
        self.assertAlmostEqual(result['score'], 116.21, places=2)

    def test_unsuitable_content_has_no_atesman_score(self):
        text = 'Ali eve gider. Ayşe kitap okur. Ali su içer ve güler.'
        cases = [
            ('Ali eve gider.', 'tr', 'prose'),
            (text, 'en', 'prose'),
            (text, 'tr', 'poetry'),
            (text, 'tr', 'formula'),
            ('a + b = c, d + e = f, g + h = i, j + k = l', 'tr', 'prose'),
            ('', 'tr', 'prose'),
        ]
        for sample, language, genre in cases:
            with self.subTest(sample=sample, language=language, genre=genre):
                self.assertIsNone(analyze(sample, language, genre)['score'])

    def test_abbreviations_and_decimals_do_not_create_extra_sentences(self):
        result = analyze('Dr. Ali 2.5 kg taşır. Öğrenciler kitabı okur ve deftere not alır.', 'tr-TR')
        self.assertEqual(result['sentences'], 2)
        self.assertIsNotNone(result['score'])

    def test_wrapped_paragraph_does_not_create_extra_sentences(self):
        self.assertEqual(analyze('Ali eve\ngider. Ayşe kitap okur. Ali su içer ve güler.')['sentences'], 3)


class SemanticTests(unittest.TestCase):
    def assert_issue(self, source, text, code):
        issues = semantic_issues(source, text, 'variants[0].items[0]')
        matching = [issue for issue in issues if issue.code == code]
        self.assertTrue(matching, f'{code} expected, got {issues}')
        self.assertEqual(matching[0].severity, 'REVIEW')
        self.assertEqual(matching[0].path, 'variants[0].items[0]')
        self.assertTrue(matching[0].source)
        self.assertTrue(matching[0].actual)

    def test_negation_change_preserves_evidence(self):
        self.assert_issue('Su bu sıcaklıkta donmaz.', 'Su bu sıcaklıkta donar.', 'SEMANTIC_NEGATION')
        self.assert_issue('Bu madde yanıcı değildir.', 'Bu madde yanıcıdır.', 'SEMANTIC_NEGATION')
        self.assert_issue('Karışım çözünür.', 'Karışım çözünmez.', 'SEMANTIC_NEGATION')

    def test_causal_order_reversal(self):
        self.assert_issue('Yağmur nedeniyle yollar ıslandı.', 'Yollar ıslandığı için yağmur yağdı.', 'SEMANTIC_CAUSAL')
        self.assert_issue('Önce tohum ekilir, sonra toprak sulanır.', 'Önce toprak sulanır, sonra tohum ekilir.', 'SEMANTIC_ORDER')

    def test_causal_connective_direction(self):
        source = 'Yağmur yağdı, bu nedenle yollar ıslandı.'
        self.assertEqual(semantic_issues(source, 'Yollar ıslandı çünkü yağmur yağdı.', 'item'), [])
        self.assert_issue(source, 'Yağmur yağdı çünkü yollar ıslandı.', 'SEMANTIC_CAUSAL')

    def test_negation_change_in_a_sentence_with_multiple_negative_predicates(self):
        source = 'Ali süt içmez ve et yemez.'
        self.assert_issue(source, 'Ali süt içer ve et yemez.', 'SEMANTIC_NEGATION')
        self.assertEqual(semantic_issues(source, 'Ali et yemez ve süt içmez.', 'item'), [])

    def test_factual_causal_prompt_requires_source_support(self):
        for prompt in ('İkinci hafta neden daha fazla kitap okundu?',
                       'Kitap sayısındaki artışın nedenini açıklayın.'):
            with self.subTest(prompt=prompt):
                self.assert_issue('İlk hafta 32, ikinci hafta 45 kitap okundu.', prompt, 'SEMANTIC_CAUSAL')
        self.assert_issue('Yağmur nedeniyle yollar ıslandı. Ali okula gitti.',
                          'Ali neden okula gitti?', 'SEMANTIC_CAUSAL')
        self.assert_issue('İkinci hafta daha fazla kitap okundu. Bunun nedeni bilinmiyor.',
                          'İkinci hafta neden daha fazla kitap okundu?', 'SEMANTIC_CAUSAL')
        self.assert_issue('Bu nedenle yollar ıslandı.', 'Yollar neden ıslandı?', 'SEMANTIC_CAUSAL')

    def test_supported_causal_prompts_and_creative_prompts_are_safe(self):
        for source, prompt in (
            ('Yollar ıslandı çünkü yağmur yağdı.', 'Yollar neden ıslandı?'),
            ('Yollar ıslandı. Çünkü yağmur yağdı.', 'Yollar neden ıslandı?'),
            ('Yağmur yağdı. Bu nedenle yollar ıslandı.', 'Yollar neden ıslandı?'),
            ('Yolların ıslanmasının nedeni yağmurdur.', 'Yollar neden ıslandı?'),
            ('Yollar ıslandı. Bunun sebebi yağmurdur.', 'Yollar neden ıslandı?'),
            ('Yağmur yağdı ve yollar ıslandı.', 'Yağmur neye neden oldu?'),
            ('İlk hafta 32, ikinci hafta 45 kitap okundu.', 'Olası bir neden öner.'),
            ('İlk hafta 32, ikinci hafta 45 kitap okundu.', 'İkinci hafta neden daha fazla kitap okunmuş olabilir?'),
            ('İlk hafta 32, ikinci hafta 45 kitap okundu.', 'Hangi hafta daha fazla? Farkı açıkla.'),
        ):
            with self.subTest(prompt=prompt):
                self.assertEqual(semantic_issues(source, prompt, 'item'), [])

    def test_new_factual_claim_requires_review(self):
        self.assert_issue('Su bu sıcaklıkta donmaz.', 'Dünya Güneş çevresinde döner.', 'SEMANTIC_UNSUPPORTED')

    def test_large_sentence_cross_product_returns_review(self):
        source = 'Ali gelir. ' * 150
        text = 'Ayşe gider. ' * 150
        self.assert_issue(source, text, 'SEMANTIC_LIMIT')

    def test_single_family_relation_copula_is_not_a_relation_change(self):
        self.assertEqual(semantic_issues("Ali, Ayşe'nin kardeşidir.", "Ali, Ayşe'nin kardeşi.", 'item'), [])

    def test_questions_instructions_and_unchanged_negation_are_safe(self):
        source = 'Su bu sıcaklıkta donmaz. Karışım çözünür.'
        for text in (
            'Su bu sıcaklıkta donar mı?',
            'Su bu sıcaklıkta donar mı, donmaz mı? Açıklayınız.',
            'Maddenin özelliklerini belirleyin.',
            'Su bu sıcaklıkta donmaz.',
            'Karışım çözünür.',
        ):
            with self.subTest(text=text):
                self.assertEqual(semantic_issues(source, text, 'item'), [])


class ConceptTests(unittest.TestCase):
    def test_missing_concept_does_not_match_substring(self):
        issues = concept_issues('Sultan kitap okur.', ['su'], '', [])
        self.assertEqual([i.code for i in issues], ['CONCEPT_MISSING'])
        self.assertEqual(issues[0].severity, 'REVIEW')

    def test_inflected_and_capitalized_turkish_concepts_match(self):
        issues = concept_issues('IŞIĞIN etkisiyle fotosentezin gerçekleştiği, besin zincirinde enerji taşındığı bilinir.',
                                ['ışık', 'fotosentez', 'besin zinciri'], '', [])
        self.assertEqual(issues, [])

    def test_comparison_replaced_by_definition_requires_review(self):
        issues = concept_issues('İki metin hakkında bilgi.', [], 'İki kaynağı karşılaştırır.', ['Birinci kaynak nedir?'])
        self.assertEqual([i.code for i in issues], ['GOAL_DRIFT'])
        self.assertEqual(issues[0].severity, 'REVIEW')

    def test_comparison_can_be_scaffolded_with_definition(self):
        issues = concept_issues('İki metin hakkında bilgi.', [], 'İki kaynağı karşılaştırır.',
                                ['Birinci kaynakta ne anlatılır?', 'İki kaynağın benzer ve farklı yönlerini yazınız.'])
        self.assertEqual(issues, [])

    def test_comparison_and_explanation_goal_requires_both_skills(self):
        source = 'İlk hafta 32, ikinci hafta 45 kitap okundu.'
        goal = 'İki miktarı karşılaştır ve farkı açıkla.'
        for prompts in (['İki haftanın kitap sayılarını sırala.'], ['Hangi hafta daha fazla?'],
                        ['Farkı listele.']):
            with self.subTest(prompts=prompts):
                issues = concept_issues(source, [], goal, prompts)
                self.assertEqual([i.code for i in issues], ['GOAL_DRIFT'])
                self.assertEqual(issues[0].severity, 'REVIEW')
        self.assertEqual(concept_issues(source, [], goal, ['Hangi hafta daha fazla? Farkı açıkla.']), [])

    def test_comparison_goal_accepts_relative_quantity_question(self):
        self.assertEqual(concept_issues('İlk hafta 32, ikinci hafta 45 kitap okundu.', [],
                                       'İki miktarı karşılaştır.', ['Hangi hafta daha fazla?']), [])


if __name__ == '__main__':
    unittest.main()
