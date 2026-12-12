"""Phase 5 evals: batch fan-out + stats (salary/skills). Deterministic/mocked."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langgraph.types import Command
from src.graph import build_graph
from src.nodes.intake import AssessResult, NormalizedRequest
from src.nodes.analyze import BatchSkillsResult, PostingSkills
from src.stats import compute_salary, compute_skills, compute_confidence, build_stats
from src.config import BATCH_SIZE


def run_batches_case():
    # 250 mocked postings -> expect 7 batches of up to 40, all IDs present once
    n = 250
    postings = [{"id": str(i), "title": "Data Analyst", "company": f"C{i}", "location": "Bangalore", "description": "SQL Python", "created": "2026-12-01T00:00:00Z", "salary_min": None, "salary_max": None, "salary_is_predicted": 0, "url": "", "currency": "INR"} for i in range(n)]

    class FakeAssessLLM:
        def with_structured_output(self, schema):
            class S:
                def invoke(self, messages):
                    return AssessResult(is_clear=True, questions=[], normalized_request=NormalizedRequest(role="Data Analyst", location="Bangalore"), assumptions=[])
            return S()

    class FakeSearchLLM:
        def __init__(self): self.called=False
        def bind_tools(self, tools): return self
        def invoke(self, messages):
            from langchain_core.messages import AIMessage, ToolMessage
            if messages and isinstance(messages[-1], ToolMessage):
                return AIMessage(content="done")
            return AIMessage(content="", tool_calls=[{"name":"search_jobs","args":{"what":"Data Analyst","where":"Bangalore","country":"in","page":1,"max_days_old":30},"id":"s1","type":"tool_call"}])

    def fake_fetch(*args, **kwargs):
        from src.schemas import SearchResult, Posting
        return SearchResult(postings=[Posting(**p) for p in postings], total_available=1000, page=1)

    class FakeExtractLLM:
        def with_structured_output(self, schema):
            return self
        def invoke(self, messages):
            # parse posting ids from message text
            text = messages[1][1]
            import ast
            # extract list literal
            start = text.find("[")
            arr = ast.literal_eval(text[start:])
            return BatchSkillsResult(results=[PostingSkills(posting_id=str(x["posting_id"]), skills=["SQL","Python"]) for x in arr])

    with patch("src.nodes.intake._llm", return_value=FakeAssessLLM()), \
         patch("src.nodes.search._llm", return_value=FakeSearchLLM()), \
         patch("src.tools.adzuna.fetch_jobs_page", side_effect=fake_fetch), \
         patch("src.nodes.analyze._llm", return_value=FakeExtractLLM()):
        g = build_graph()
        r = g.invoke({"request":{"role":"Data Analyst","location":"Bangalore","seniority":"any","work_mode":"any","currency":"local","details":""},"country_code":"in"}, config={"configurable":{"thread_id":"p5-batches"}})

    batch_results = r.get("batch_results") or []
    # each entry is a batch payload
    batch_sizes = [len(b.get("results") or []) for b in batch_results]
    all_ids = []
    for b in batch_results:
        for item in b.get("results") or []:
            all_ids.append(str(item.get("posting_id")))
    unique = len(set(all_ids))
    ok = len(batch_results) == 7 and all(s <= 40 for s in batch_sizes) and sum(batch_sizes) == 250 and unique == 250
    return ok, f"batches={len(batch_results)} sizes={batch_sizes} total_ids={len(all_ids)} unique_ids={unique}"


def main():
    results = []

    # Case 1: 250 postings => 7 batches
    try:
        ok, actual = run_batches_case()
    except Exception as e:
        ok, actual = False, f"ERROR {type(e).__name__}: {e}"
    results.append({
        "id": "P5-batches-250",
        "what_it_checks": "250 postings fan out into 7 batches of <=40 and all IDs present once",
        "input": "250 mocked postings",
        "expected": "7 batches, sizes <=40, 250 ids, 250 unique",
        "actual": actual,
        "pass": ok,
    })

    # Case 2: salary stated + predicted excluded
    postings = [
        {"id":"1","salary_min":400000,"salary_max":400000,"salary_is_predicted":0,"currency":"INR"},
        {"id":"2","salary_min":600000,"salary_max":600000,"salary_is_predicted":0,"currency":"INR"},
        {"id":"3","salary_min":800000,"salary_max":800000,"salary_is_predicted":0,"currency":"INR"},
        {"id":"4","salary_min":1000000,"salary_max":1000000,"salary_is_predicted":0,"currency":"INR"},
        {"id":"5","salary_min":1200000,"salary_max":1200000,"salary_is_predicted":0,"currency":"INR"},
        {"id":"6","salary_min":5000000,"salary_max":5000000,"salary_is_predicted":1,"currency":"INR"},
    ]
    sal = compute_salary(postings, target_currency="INR")
    ok = sal.get("median")==800000.0 and sal.get("p25")==600000.0 and sal.get("p75")==1000000.0 and sal.get("predicted_excluded")==1 and sal.get("postings_with_disclosed_salary")==5
    results.append({
        "id": "P5-salary-predicted",
        "what_it_checks": "Salary excludes predicted and computes median/p25/p75",
        "input": "5 disclosed (4,6,8,10,12 lakh INR) + 1 predicted 50 lakh",
        "expected": "median=800000 p25=600000 p75=1000000 predicted_excluded=1 disclosed=5",
        "actual": f"median={sal.get('median')} p25={sal.get('p25')} p75={sal.get('p75')} predicted_excluded={sal.get('predicted_excluded')} disclosed={sal.get('postings_with_disclosed_salary')} status={sal.get('status')}",
        "pass": ok,
    })

    # Case 3: no disclosed salary
    sal2 = compute_salary([{"id":"1","salary_min":None,"salary_max":None,"salary_is_predicted":0,"currency":"INR"}], target_currency="INR")
    ok = sal2.get("status")=="insufficient_data" and sal2.get("band") is None
    results.append({
        "id": "P5-salary-insufficient",
        "what_it_checks": "No disclosed salary returns insufficient_data and null band",
        "input": "posting with no salary",
        "expected": "status=insufficient_data band=None",
        "actual": f"status={sal2.get('status')} band={sal2.get('band')} median={sal2.get('median')}",
        "pass": ok,
    })

    # Case 4: skills alias merge counted once per posting
    skills = compute_skills([{"posting_id":"1","skills":["Postgres","PostgreSQL","SQL"]},{"posting_id":"2","skills":["Python"]}])
    names = {s["name"]: s["count"] for s in skills.get("top_skills",[])}
    ok = names.get("PostgreSQL")==1 and names.get("SQL")==1 and names.get("Python")==1
    results.append({
        "id": "P5-skill-alias",
        "what_it_checks": "Postgres/PostgreSQL merged and counted once per posting",
        "input": "posting1 has Postgres + PostgreSQL + SQL; posting2 has Python",
        "expected": "PostgreSQL count 1, SQL count 1, Python count 1",
        "actual": f"top_skills={skills.get('top_skills')}",
        "pass": ok,
    })

    # Case 5: confidence mapping
    confs = [compute_confidence(35), compute_confidence(15), compute_confidence(4)]
    ok = confs == ["High","Medium","Low"]
    results.append({
        "id": "P5-confidence",
        "what_it_checks": "Confidence mapping by evidence count",
        "input": "35, 15, 4",
        "expected": "High, Medium, Low",
        "actual": str(confs),
        "pass": ok,
    })

    print(f"{'ID':<24} {'PASS':<6} EXPECTED")
    print(f"{'':24} {'':6} ACTUAL")
    print("-" * 150)
    for r in results:
        p = {True:'PASS',False:'FAIL',None:'SKIP'}[r['pass']]
        print(f"{r['id']:<24} {p:<6} {r['expected']}")
        print(f"{'':24} {'':6} {str(r['actual'])[:260]}")
    out = Path(__file__).resolve().parents[1] / "evals" / "results" / "phase5.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Phase 5 Eval Results","","Date: 2026-12-12","","| ID | What it checks | Input | Expected | Actual | PASS/FAIL |","|---|---|---|---|---|---|"]
    for r in results:
        p = {True:'PASS',False:'FAIL',None:'SKIP'}[r['pass']]
        lines.append(f"| {r['id']} | {r['what_it_checks']} | {r['input']} | {r['expected']} | {str(r['actual']).replace('|','/')[:300]} | {p} |")
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved: {out}")
    return 0 if all(r['pass'] is not False for r in results) else 1

if __name__ == "__main__":
    raise SystemExit(main())
