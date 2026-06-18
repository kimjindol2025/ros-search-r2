#!/usr/bin/env python3
"""
ros-search-r2: minimal search engine PoC (standard library only).

Pipeline: ingest (directory walk) -> document store -> tokenizer
          -> inverted index -> query -> BM25 ranking.

Index is persisted as a single JSON file. No external dependencies.
"""
import sys
import os
import re
import json
import math
import argparse
from collections import defaultdict, Counter

DEFAULT_INDEX = "index.json"

# ---------------------------------------------------------------------------
# tokenizer
# ---------------------------------------------------------------------------
_TOKEN_RE = re.compile(r"[a-z0-9]+")

def tokenize(text):
    """Lowercase, split on non-alphanumeric. Minimal: no stemming, no stopwords."""
    return _TOKEN_RE.findall(text.lower())


# ---------------------------------------------------------------------------
# index data structure
#   {
#     "docs":   {doc_id: {"path": str, "len": int}},
#     "df":     {term: document_frequency},
#     "postings": {term: {doc_id: term_frequency}},
#     "N": number_of_docs,
#     "avgdl": average_document_length
#   }
# ---------------------------------------------------------------------------

def new_index():
    return {"docs": {}, "df": {}, "postings": {}, "N": 0, "avgdl": 0.0}


def add_document(index, doc_id, path, text):
    tokens = tokenize(text)
    tf = Counter(tokens)
    index["docs"][doc_id] = {"path": path, "len": len(tokens)}
    for term, count in tf.items():
        if term not in index["postings"]:
            index["postings"][term] = {}
            index["df"][term] = 0
        index["postings"][term][doc_id] = count
        index["df"][term] += 1


def finalize(index):
    index["N"] = len(index["docs"])
    total_len = sum(d["len"] for d in index["docs"].values())
    index["avgdl"] = (total_len / index["N"]) if index["N"] else 0.0


def ingest_dir(root, exts):
    index = new_index()
    count = 0
    for dirpath, _dirs, files in os.walk(root):
        for fn in sorted(files):
            if exts and not any(fn.lower().endswith(e) for e in exts):
                continue
            full = os.path.join(dirpath, fn)
            try:
                with open(full, "r", encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except (OSError, UnicodeError) as e:
                print(f"skip {full}: {e}", file=sys.stderr)
                continue
            doc_id = str(count)
            add_document(index, doc_id, full, text)
            count += 1
    finalize(index)
    return index


def save_index(index, path):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(index, fh)


def load_index(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
# BM25 ranking (Robertson/Sparck Jones form)
# ---------------------------------------------------------------------------
def bm25_search(index, query, top_k=10, k1=1.5, b=0.75):
    q_terms = tokenize(query)
    N = index["N"]
    avgdl = index["avgdl"] or 1.0
    scores = defaultdict(float)

    for term in q_terms:
        if term not in index["postings"]:
            continue
        df = index["df"][term]
        # idf with +1 inside log to keep it non-negative for common terms
        idf = math.log(1 + (N - df + 0.5) / (df + 0.5))
        for doc_id, tf in index["postings"][term].items():
            dl = index["docs"][doc_id]["len"]
            denom = tf + k1 * (1 - b + b * dl / avgdl)
            scores[doc_id] += idf * (tf * (k1 + 1)) / denom

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    results = []
    for doc_id, score in ranked[:top_k]:
        results.append((score, index["docs"][doc_id]["path"]))
    return results


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def cmd_ingest(args):
    exts = [e if e.startswith(".") else "." + e for e in args.ext] if args.ext else []
    index = ingest_dir(args.dir, exts)
    save_index(index, args.index)
    print(f"ingested {index['N']} docs, {len(index['postings'])} unique terms, "
          f"avgdl={index['avgdl']:.1f} -> {args.index}")


def cmd_query(args):
    index = load_index(args.index)
    results = bm25_search(index, args.query, top_k=args.top)
    if not results:
        print("no results")
        return
    for rank, (score, path) in enumerate(results, 1):
        print(f"{rank:>2}. {score:7.4f}  {path}")


def cmd_test(args):
    run_selftest()


# ---------------------------------------------------------------------------
# self test (in-memory, no files needed)
# ---------------------------------------------------------------------------
def run_selftest():
    failures = 0

    def check(name, cond):
        nonlocal failures
        status = "PASS" if cond else "FAIL"
        if not cond:
            failures += 1
        print(f"[{status}] {name}")

    # tokenizer
    check("tokenize basic", tokenize("Hello, World! 42") == ["hello", "world", "42"])
    check("tokenize empty", tokenize("") == [])

    # build a tiny corpus
    idx = new_index()
    add_document(idx, "0", "doc0", "the cat sat on the mat")
    add_document(idx, "1", "doc1", "the dog sat on the log")
    add_document(idx, "2", "doc2", "the cat and the cat play with a dog cat")
    finalize(idx)

    check("N counts docs", idx["N"] == 3)
    check("df of 'the' is 3", idx["df"]["the"] == 3)
    check("df of 'cat' is 2", idx["df"]["cat"] == 2)
    check("postings tf cat in doc2 is 3", idx["postings"]["cat"]["2"] == 3)

    # query: 'cat' should return docs 0 and 2, not doc1
    res = bm25_search(idx, "cat", top_k=10)
    paths = [p for _, p in res]
    check("query 'cat' returns 2 docs", len(res) == 2)
    check("query 'cat' excludes doc1", "doc1" not in paths)

    # doc2 has 'cat' twice -> should outrank doc0 (which has it once)
    check("query 'cat' ranks doc2 first", paths and paths[0] == "doc2")

    # rare term 'play' only in doc2
    res2 = bm25_search(idx, "play", top_k=10)
    check("query 'play' returns only doc2",
          len(res2) == 1 and res2[0][1] == "doc2")

    # multi-term query
    res3 = bm25_search(idx, "dog log", top_k=10)
    check("query 'dog log' top is doc1", res3 and res3[0][1] == "doc1")

    # unknown term
    check("query unknown term empty", bm25_search(idx, "zzzzz") == [])

    # persistence round-trip
    tmp = "._selftest_index.json"
    save_index(idx, tmp)
    idx2 = load_index(tmp)
    os.remove(tmp)
    res4 = bm25_search(idx2, "cat")
    check("round-trip query matches", [p for _, p in res4] == paths)

    print(f"\n{'ALL PASS' if failures == 0 else str(failures) + ' FAILURE(S)'}")
    sys.exit(1 if failures else 0)


def main():
    p = argparse.ArgumentParser(description="minimal BM25 search engine PoC")
    sub = p.add_subparsers(dest="cmd")

    pi = sub.add_parser("ingest", help="index a directory")
    pi.add_argument("dir")
    pi.add_argument("--index", default=DEFAULT_INDEX)
    pi.add_argument("--ext", nargs="*", default=["txt", "md"],
                    help="file extensions to index (default: txt md)")
    pi.set_defaults(func=cmd_ingest)

    pq = sub.add_parser("query", help="query the index")
    pq.add_argument("query")
    pq.add_argument("--index", default=DEFAULT_INDEX)
    pq.add_argument("--top", type=int, default=10)
    pq.set_defaults(func=cmd_query)

    pt = sub.add_parser("test", help="run self-tests")
    pt.set_defaults(func=cmd_test)

    # allow --test as a shortcut
    args, _ = p.parse_known_args()
    if "--test" in sys.argv:
        run_selftest()
        return
    if not getattr(args, "cmd", None):
        p.print_help()
        return
    args.func(args)


if __name__ == "__main__":
    main()
