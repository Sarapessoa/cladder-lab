import json
import unittest
from pathlib import Path

from cladder_lab.graph_parser import extract_steps, parse_graph

ROOT = Path(__file__).resolve().parents[1]


class GraphParserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.aliases = json.loads((ROOT / "config/node-aliases-v3.json").read_text())

    def test_nested_numbered_lists_are_not_step_headers(self):
        steps = extract_steps('Step 1) a -> b\nStep 2) marginal probability\nStep 5) Reasoning\n1. First\n2. Second\nStep 6) Done')
        self.assertEqual(steps[1], 'a -> b')
        self.assertIn('2. Second', steps[5])

    def test_explicit_final_graph_ignores_explanatory_arrows(self):
        text = 'Yupt has an effect -> `yupt -> zupj`\nSo the causal graph is:\n`yupt -> zupj, muvq -> zupj`'
        parsed = parse_graph(text, {"X": "yupt", "Y": "muvq", "V3": "zupj"}, self.aliases)
        self.assertEqual(parsed['status'], 'parsed')
        self.assertEqual(parsed['edges'], [['X', 'V3'], ['Y', 'V3']])

    def test_extra_edge_is_not_corrected_toward_reference(self):
        text = 'The causal graph is: Personality -> RelationshipStatus, Appearance -> RelationshipStatus, Personality -> Appearance'
        parsed = parse_graph(text, {"X": "personality", "Y": "appearance", "V3": "relationship status"}, self.aliases)
        self.assertEqual(len(parsed['edges']), 3)
        self.assertIn(['X', 'Y'], parsed['edges'])

    def test_declared_letter_aliases_are_grounded_without_guessing(self):
        text = 'liking spicy food (let’s call it \\( S \\)) and the forest being on fire (\\( F \\)).\nThe causal graph is:\n```\nS -> F\nSmoker -> F\n```'
        mapping = {"X": "liking spicy food", "Y": "the forest", "V2": "the smoker"}
        parsed = parse_graph(text, mapping, self.aliases)
        self.assertEqual(parsed['status'], 'parsed')
        self.assertEqual(len(parsed['declarations']), 2)
        self.assertEqual(parse_graph('S -> F', mapping, self.aliases)['status'], 'unresolved_nodes_or_format')

    def test_aliases_are_scoped_to_present_reference_names(self):
        result = parse_graph('Yield -> Price', {"X": "supply", "Y": "price"}, self.aliases)
        self.assertEqual(result['status'], 'unresolved_nodes_or_format')

    def test_colliding_aliases_fail_instead_of_choosing_a_node(self):
        catalog = {"entries": [{"canonical_name": "foo", "aliases": ["same"]}, {"canonical_name": "bar", "aliases": ["same"]}]}
        parsed = parse_graph('same -> baz', {"X": "foo", "Y": "bar", "V1": "baz"}, catalog)
        self.assertEqual(parsed['status'], 'unresolved_nodes_or_format')
        self.assertEqual(parsed['unresolved'][0]['reason'], 'ambiguous_name')

    def test_alias_renaming_does_not_infer_causal_roles(self):
        result = parse_graph('Let X = appearance; Y = personality;\nX -> Y', {"X": "personality", "Y": "appearance"}, self.aliases)
        self.assertEqual(result['edges'], [['Y', 'X']])
