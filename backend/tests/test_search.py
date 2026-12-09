import unittest
from collections import Counter

from paper_search.main import create_app


class SQLiteSearchRoutesTests(unittest.TestCase):
    def test_each_search_route_is_registered_once(self):
        methods_by_path = Counter()
        for route in create_app().routes:
            # Newer FastAPI versions retain nested router contexts instead of flattening routes.
            contexts = route.effective_route_contexts() if hasattr(route, "effective_route_contexts") else (route,)
            for context in contexts:
                if "GET" in (context.methods or ()):
                    methods_by_path[context.path] += 1

        self.assertEqual(methods_by_path["/api/v1/search"], 1)
        self.assertEqual(methods_by_path["/api/v1/search/export"], 1)


if __name__ == "__main__":
    unittest.main()
