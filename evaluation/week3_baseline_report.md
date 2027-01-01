# M1 Week 3 Baseline Verification Report (CSM-A08)

- Owner: Danda Chandralekha (23BQ1A4236)
- Pilot Subset: 15 SWE-bench-Lite tasks (`selected_tasks.csv`, `seed=42`)
- Zero-Leakage Check: `selected_tasks.csv` has no `patch`, `test_patch`, `FAIL_TO_PASS` or `PASS_TO_PASS` column. The runner stops with an error if any of them appears.
- Gold Harness Export: `evaluation/results/gold_predictions.jsonl` (15 tasks)

## Results: naive regex baseline (`top_k=5`)

| Metric | Value |
|---|---|
| Hit@5 | 0.0 |
| Recall@5 | 0.0 |
| MRR | 0.0 |

## Why the score is zero

- 13 of the 15 issues do not mention any `.py` file, so the regex has nothing to return.
- `pytest-5227` mentions `utils.py` and `multipart.py`, but the fix is in `src/_pytest/logging.py`.
- `django-12915` does mention the correct file, at rank 2, but as a traceback path (`.../src/django/django/contrib/staticfiles/handlers.py`). Scoring needs an exact path match, so it counts as a miss. Matching on the path ending would give Hit@5 = 0.0667 and MRR = 0.0333.

Issue text alone is not enough to locate the file to fix. This is the score that BM25 / Selective RAG retrieval in M4 has to beat.

## Scope

This is a retrieval-only baseline. It generates no patches and runs no tests, so the patch and test metrics in `summary.json` are 0. Running the gold patches through Docker is a separate step and is not covered here.

## Reproduce

```
python -m pytest tests/test_m1_evaluation.py tests/test_m1_baseline_runner.py -v
python -m evaluation.baseline_runner
```
