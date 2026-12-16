#!/usr/bin/env python3
"""
Retrieval (and optional answer) eval for AI Codebase Engineer.

Usage:
  python run_eval.py --questions eval_questions.jsonl                 # retrieval only (no Gemini calls)
  python run_eval.py --questions eval_questions.jsonl --ask           # also call /ask and save answers for manual grading
  python run_eval.py --questions eval_questions.jsonl --top-k 10 --label after_chunking_fix

Each line of the questions file is JSON:
  {"id": "req-01", "repo_url": "https://github.com/psf/requests",
   "question": "Where are redirects handled?", "expected_files": ["src/requests/sessions.py"]}
expected_files = files that contain the answer. YOU decide these by reading the repo, not the tool.
"""
import argparse, csv, json, statistics, sys, time, urllib.request, urllib.error
from collections import OrderedDict
from pathlib import Path


def post(base, path, payload, timeout=180):
    req = urllib.request.Request(
        base.rstrip("/") + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    for attempt in range(6):
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = json.loads(r.read().decode())
            return body, time.perf_counter() - t0
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 5:
                print("  (server rate limit reached, waiting 20s...)")
                time.sleep(20)
                continue
            body = {"success": False, "error": f"HTTP {e.code}: {e.read().decode()[:300]}"}
            return body, time.perf_counter() - t0


def norm(p):
    return str(p).replace("\\", "/").lstrip("./").lower()


def file_matches(retrieved, expected):
    r = norm(retrieved)
    return any(r.endswith(norm(e)) for e in expected)


def first_correct_rank(files, expected):
    """1-based rank of first retrieved chunk whose file is expected; 0 if none."""
    for i, f in enumerate(files, 1):
        if file_matches(f, expected):
            return i
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--questions", required=True)
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--ask", action="store_true", help="also call /ask (uses Gemini quota)")
    ap.add_argument("--label", default="baseline", help="name for this run, e.g. baseline / after_fix")
    ap.add_argument("--out-dir", default="eval_results")
    args = ap.parse_args()

    qs = [json.loads(l) for l in Path(args.questions).read_text(encoding="utf-8").splitlines() if l.strip()]
    repos = OrderedDict()
    for q in qs:
        repos.setdefault(q["repo_url"], None)

    for url in repos:
        print(f"[ingest] {url}")
        res, _ = post(args.base_url, "/ingest", {"repo_url": url})
        if not res.get("success"):
            sys.exit(f"ingest failed for {url}: {res.get('error')}")
        path = res["cloned_to"]
        print(f"[chunk]  {path}")
        ch, _ = post(args.base_url, "/chunk", {"repo_path": path})
        if ch.get("success") is False:
            sys.exit(f"chunk failed for {url}: {ch.get('error')}")
        repos[url] = path

    rows = []
    for q in qs:
        path = repos[q["repo_url"]]
        res, lat = post(args.base_url, "/retrieve",
                        {"repo_path": path, "query": q["question"], "top_k": args.top_k})
        if not isinstance(res, dict) or res.get("success") is False or "results" not in res:
            sys.exit(f"\n/retrieve failed for {q['id']}: {res.get('error') if isinstance(res, dict) else res}\n"
                     "Check the server terminal for the error. Not writing results.")
        results = res.get("results", [])
        files = [(r.get("chunk") or {}).get("file", "") for r in results]
        rank = first_correct_rank(files, q["expected_files"])
        row = {
            "id": q["id"], "repo": q["repo_url"], "question": q["question"],
            "expected_files": ";".join(q["expected_files"]),
            "top_files": ";".join(files[:args.top_k]),
            "first_correct_rank": rank,
            "hit@1": int(rank == 1),
            f"hit@{args.top_k}": int(rank >= 1),
            "rr": (1 / rank) if rank else 0.0,
            "retrieve_s": round(lat, 3),
            "answer": "", "answer_sources": "", "ask_s": "", "manual_score_0_1_2": "",
        }
        if args.ask:
            a, alat = post(args.base_url, "/ask",
                           {"repo_path": path, "question": q["question"], "top_k": args.top_k})
            row["answer"] = (a.get("answer") or a.get("error") or "")[:2000].replace("\n", " ")
            row["answer_sources"] = json.dumps(a.get("sources", ""))[:500]
            row["ask_s"] = round(alat, 3)
        rows.append(row)
        print(f"  {q['id']}: rank={rank or '-'}  ({lat:.2f}s)")

    out = Path(args.out_dir); out.mkdir(exist_ok=True)
    csv_path = out / f"{args.label}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

    n = len(rows); k = args.top_k
    summary = {
        "label": args.label, "questions": n, "top_k": k,
        "hit@1": round(sum(r["hit@1"] for r in rows) / n, 3),
        f"recall@{k}": round(sum(r[f"hit@{k}"] for r in rows) / n, 3),
        "MRR": round(sum(r["rr"] for r in rows) / n, 3),
        "median_retrieve_s": round(statistics.median(r["retrieve_s"] for r in rows), 3),
    }
    (out / f"{args.label}_summary.json").write_text(json.dumps(summary, indent=2))
    print("\n=== SUMMARY ===")
    for k_, v in summary.items():
        print(f"{k_}: {v}")

    splits = sorted({q.get("split") for q in qs if q.get("split")})
    for sp in splits:
        sub = [r for r, q in zip(rows, qs) if q.get("split") == sp]
        m = len(sub)
        print(f"[{sp}] n={m}  hit@1={sum(r['hit@1'] for r in sub)/m:.3f}  "
              f"recall@{k}={sum(r[f'hit@{k}'] for r in sub)/m:.3f}  "
              f"MRR={sum(r['rr'] for r in sub)/m:.3f}")
    print(f"\nPer-question results: {csv_path}")
    print("Read every row where first_correct_rank is 0 or > 1: that is where the fixes are.")


if __name__ == "__main__":
    main()
