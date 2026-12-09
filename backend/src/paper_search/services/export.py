"""Generate a UTF-8 CSV from the full ordered set of hits."""

import csv
from io import StringIO

from .index import SearchIndex
from .search import SearchQuery, rank

COLUMNS = ("paper_id", "title", "authors", "year", "keywords", "abstract", "score")


def export_csv(index: SearchIndex, query: SearchQuery) -> str:
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(COLUMNS)
    for hit in rank(index, query):
        document = hit.document
        writer.writerow((
            document.paper_id, document.title, ";".join(document.authors), document.year,
            ";".join(document.keywords), document.abstract, hit.score,
        ))
    return output.getvalue()
