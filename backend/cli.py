"""Phase 1 smoke: fetch real Adzuna results for a clear request."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.tools.adzuna import search_jobs, AdzunaError


def main() -> int:
    what = sys.argv[1] if len(sys.argv) > 1 else "data analyst"
    where = sys.argv[2] if len(sys.argv) > 2 else "Bangalore"
    country = sys.argv[3] if len(sys.argv) > 3 else "in"
    try:
        result = search_jobs(what=what, where=where, country=country, page=1)
    except AdzunaError as e:
        print(f"ERROR: {e}")
        return 1
    except Exception as e:
        print(f"ERROR: {type(e).__name__}: {e}")
        return 1

    print(f"total_available={result.total_available} fetched={len(result.postings)}")
    for p in result.postings[:5]:
        print(json.dumps({
            "id": p.id,
            "title": p.title,
            "company": p.company,
            "location": p.location,
            "created": p.created,
            "salary_min": p.salary_min,
            "salary_max": p.salary_max,
            "salary_is_predicted": p.salary_is_predicted,
        }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
