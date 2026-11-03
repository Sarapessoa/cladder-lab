import unittest

from cladder_lab.review_graphs import review_graph


class GraphReviewTests(unittest.TestCase):
    def test_camel_and_snake_case_preserve_the_same_node_identity(self):
        mapping = {"X": "personality", "Y": "appearance", "V3": "relationship status"}
        result = review_graph("Personality -> RelationshipStatus, Appearance -> relationship_status", mapping, "X->V3,Y->V3")
        self.assertTrue(result["correct"])

    def test_format_review_does_not_invent_meanings_for_letters(self):
        mapping = {"X": "treatment", "Y": "outcome"}
        self.assertEqual(review_graph("A -> B", mapping, "X->Y")["status"], "unresolved_nodes_or_format")

    def test_direction_errors_survive_format_normalization(self):
        mapping = {"X": "risk factor", "Y": "health outcome"}
        result = review_graph("HealthOutcome -> RiskFactor", mapping, "X->Y")
        self.assertFalse(result["correct"])
        self.assertEqual(result["shd_reversal_cost_1"], 1)
