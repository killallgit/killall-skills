"""Offline recipe contracts; these do not validate live search backends."""
import json
from pathlib import Path
import re
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1] / "agent-definitions"
NAME = "engineering-search-relevance-engineer"


def bodies():
    return [
        (ROOT / host / f"{NAME}.md").read_text().split("---", 2)[2].strip()
        for host in ("claude", "pi")
    ] + [tomllib.loads((ROOT / "codex" / f"{NAME}.toml").read_text())["developer_instructions"].strip()]


def examples(body):
    return [
        (endpoint, json.loads(payload))
        for endpoint, payload in re.findall(r"```json\n([^\n]+)\n(.*?)\n```", body, re.S)
    ]


class SearchAgentRecipeTests(unittest.TestCase):
    def test_prompt_bodies_match(self):
        claude, pi, codex = bodies()
        self.assertEqual(claude, pi)
        self.assertEqual(claude, codex)

    def test_backend_mapping_contracts(self):
        for body in bodies():
            snippets = examples(body)
            self.assertEqual(len(snippets), 5)
            (es_endpoint, es), (os_endpoint, opensearch) = snippets[:2]
            self.assertEqual(es_endpoint, "PUT products_v7")
            self.assertEqual(os_endpoint, es_endpoint)
            es_synonyms = es["settings"]["analysis"]["filter"]["synonyms_query_time"]
            self.assertEqual(es_synonyms, {
                "type": "synonym_graph", "synonyms_set": "product-synonyms", "updateable": True,
            })
            self.assertEqual(es["mappings"]["properties"]["title_embedding"], {
                "type": "dense_vector", "dims": 768, "index": True, "similarity": "cosine",
            })
            self.assertTrue(opensearch["settings"]["index.knn"])
            os_synonyms = opensearch["settings"]["analysis"]["filter"]["synonyms_query_time"]
            self.assertEqual(os_synonyms["type"], "synonym_graph")
            self.assertTrue(os_synonyms["synonyms"])
            self.assertNotIn("synonyms_set", os_synonyms)
            self.assertNotIn("updateable", os_synonyms)
            self.assertEqual(opensearch["mappings"]["properties"]["title_embedding"], {
                "type": "knn_vector", "dimension": 768,
                "method": {"name": "hnsw", "engine": "lucene", "space_type": "cosinesimil"},
            })
            for mapping in (es, opensearch):
                analysis = mapping["settings"]["analysis"]
                self.assertNotIn("synonyms_query_time", analysis["analyzer"]["english_index"]["filter"])
                self.assertIn("synonyms_query_time", analysis["analyzer"]["english_search"]["filter"])
                for field in ("title", "description"):
                    self.assertEqual(mapping["mappings"]["properties"][field]["search_analyzer"], "english_search")
            self.assertIn("Mapping and Analyzer Design (Elasticsearch)", body)
            self.assertIn("Mapping and Analyzer Design (OpenSearch)", body)
            self.assertIn("before creating this index", body)
            self.assertIn("not reloading a managed synonym set", body)

    def test_ratings_match_concrete_evaluation_index(self):
        for body in bodies():
            snippets = examples(body)
            endpoint, evaluation = snippets[-1]
            method, target = endpoint.split()
            index, api = target.split("/")
            self.assertEqual((method, api), ("POST", "_rank_eval"))
            self.assertEqual(index, snippets[0][0].split()[1])
            self.assertEqual(index, "products_v7")
            for request in evaluation["requests"]:
                self.assertTrue(request["ratings"])
                self.assertEqual({rating["_index"] for rating in request["ratings"]}, {index})
                self.assertEqual([rating["rating"] for rating in request["ratings"]], [3, 2, 0])
            self.assertEqual(evaluation["metric"], {"dcg": {"k": 10, "normalize": True}})
            self.assertIn("Resolve the `products` alias", body)
            self.assertIn("rewrite every rating's `_index`", body)
            self.assertIn("for each evaluated version", body)

    def test_hybrid_recipe_is_backend_specific(self):
        for body in bodies():
            _, hybrid = examples(body)[-2]
            knn = hybrid["retriever"]["rrf"]["retrievers"][1]["knn"]
            self.assertEqual(knn["field"], "title_embedding")
            self.assertEqual(knn["query_vector_builder"]["text_embedding"]["model_id"], "my-embedding-model")
            self.assertIn("Hybrid Retrieval with Reciprocal Rank Fusion (Elasticsearch)", body)
            self.assertIn("768-dimensional vectors compatible with the indexed embeddings", body)
            self.assertIn("OpenSearch 2.19+", body)
            self.assertIn("`score-ranker-processor` configured for `rrf`", body)
            self.assertIn("score-based fusion, not RRF", body)
            self.assertNotIn("the equivalent is a `hybrid` query with a normalization processor", body)


if __name__ == "__main__":
    unittest.main()
