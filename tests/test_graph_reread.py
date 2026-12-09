import unittest

from cladder_lab.graph_reread import match_variable, reread_graph


class GraphRereadV4Tests(unittest.TestCase):
    def test_partial_names_and_camel_case_resolve_to_one_variable(self):
        names = {"X": "eating citrus", "V2": "vitmain C", "Y": "scurvy"}
        parsed = reread_graph("The causal graph is: citrus -> vitaminC -> scurvy", "", names)
        self.assertEqual(parsed["status"], "parsed")
        self.assertEqual(parsed["edges"], [["V2", "Y"], ["X", "V2"]])

    def test_latex_arrows_and_model_symbols(self):
        names = {"X": "smoking", "V2": "effort", "Y": "college admission"}
        step = r"- Smoking (S)\n- Effort / being hard-working (E)\n- College admission (C)\nSo the causal graph is: \( S \to E \), \( S \rightarrow C \), E -> C"
        parsed = reread_graph(step, step, names)
        self.assertEqual(parsed["status"], "parsed")
        self.assertEqual(parsed["edges"], [["V2", "Y"], ["X", "V2"], ["X", "Y"]])

    def test_unknown_variable_is_not_dropped_silently(self):
        names = {"X": "smoking", "Y": "cancer"}
        parsed = reread_graph("The causal graph is: smoking -> tar, tar -> cancer", "", names)
        self.assertEqual(parsed["status"], "unresolved_nodes_or_format")
        self.assertEqual(parsed["edges"], [])

    def test_ambiguous_word_is_not_guessed(self):
        label, reason = match_variable("status", {"X": "income status", "Y": "health status"})
        self.assertIsNone(label)
        label, reason = match_variable("level", {"X": "education level", "Y": "salary level"})
        self.assertIsNone(label)
        self.assertEqual(reason, "ambiguous_name")

    def test_similar_but_different_word_is_not_a_typo(self):
        self.assertIsNone(match_variable("working", {"X": "smoking", "Y": "college admission"})[0])
        self.assertEqual(match_variable("jyka", {"X": "jyxa", "Y": "lirg"})[0], "X")

    def test_final_graph_statement_wins_over_explanation(self):
        names = {"X": "smoking", "V2": "tar", "Y": "cancer"}
        step = "Not smoking -> cancer directly.\nThe causal graph is: smoking -> tar, tar -> cancer"
        self.assertEqual(reread_graph(step, step, names)["edges"], [["V2", "Y"], ["X", "V2"]])

    def test_step_one_recovered_when_headers_repeat(self):
        text = "Step 1: Extract the causal graph\nrain -> mud\nStep 2: query\nfoo\nStep 2: again"
        self.assertEqual(reread_graph("", text, {"X": "rain", "Y": "mud"})["edges"], [["X", "Y"]])


    def test_let_declarations_and_plurals(self):
        names = {"X": "eating citrus", "V2": "vitmain C", "Y": "scurvy"}
        step = "Let X = eating citrus; V2 = vitamin C; Y = scurvy.\nX->V2,V2->Y"
        self.assertEqual(reread_graph(step, step, names)["edges"], [["V2", "Y"], ["X", "V2"]])
        self.assertEqual(match_variable("Confounder", {"V1": "unobserved confounders", "X": "smoking"})[0], "V1")

    def test_step_word_is_not_a_symbol(self):
        names = {"X": "rain", "Y": "mud"}
        step = "Step 1: rain causes mud.\nThe causal graph is: rain -> mud"
        self.assertEqual(reread_graph(step, step, names)["edges"], [["X", "Y"]])


if __name__ == "__main__":
    unittest.main()
