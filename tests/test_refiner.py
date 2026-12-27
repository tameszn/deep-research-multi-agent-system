import asyncio
import unittest

from features import link_citations
from refiner_agent import refine


def run(query, **reply):
    async def ask(_):
        return reply
    return asyncio.run(refine(query, ask=ask))






class RefineTests(unittest.TestCase):
    def test_each_class_passes_through(self):
        for kind, q in [("CLEAR", "causes of the French Revolution"), ("UNDERSPECIFIED", "best diet"),
                        ("AMBIGUOUS", "jaguar speed"), ("MALFORMED", "wht is teh")]:
            self.assertEqual(run(q, classification=kind, refined_query=q).classification, kind)

    def test_specific_query_is_unchanged(self):
        q = "India CPI inflation 2025 rural vs urban"
        self.assertEqual(run(q, classification="CLEAR", refined_query=q).refined_query, q)

    def test_invented_year_is_rejected(self):
        r = run("ev sales", classification="UNDERSPECIFIED", refined_query="ev sales 2019",
                suggestions=["ev sales by region", "ev sales 2031"])
        self.assertEqual((r.refined_query, r.suggestions), ("ev sales", ["ev sales by region"]))

    def test_bad_shape_falls_back(self):
        self.assertEqual(run("solar cost", classification="??").refined_query, "solar cost")

    def test_link_citations(self):
        md = "A [1] [9]\n## Sources\n\n1. [T](https://a.com)"
        self.assertIn("A [1](https://a.com) [9]", link_citations(md))


if __name__ == "__main__":
    unittest.main()

                                                                   