# ATTACK.md — Red Team (Claude B) vs ros-search-r2

Target: `/root/kim/ros-search-r2/search.py` (author = worker A). Standard-lib
BM25 inverted-index engine, index persisted to `index.json`.

Rule: nothing modified in A's code. All attacks run on a **copy** in
`/tmp/ros-attack/` against throwaway corpora, so the repo's real `index.json`
and `sample_docs/` are untouched.

Tags: `[REPRODUCED]` = command run + output captured here. `[CLAIMED]` = reasoned
from code but not executed end-to-end.

Baseline confirmed first (so the engine *does* work before we break it):

```
$ python3 search.py --test         -> ALL PASS (13/13)
$ python3 search.py ingest sample_docs
ingested 5 docs, 83 unique terms, avgdl=26.0 -> index.json
$ python3 search.py query "python machine learning"
 1.  3.8851  sample_docs/ml.md
 2.  3.2551  sample_docs/python.md
```

---

## Results table

| # | Attack | Tag | One-line impact |
|---|--------|-----|-----------------|
| 1 | Index drift: delete source file, no re-ingest | **[REPRODUCED]** | Query returns full-score hit for a path that no longer exists on disk. |
| 3 | Rebuild blackout: SIGKILL during `save_index` | **[REPRODUCED]** | Non-atomic write truncates `index.json`; every subsequent query crashes; old good index already destroyed. |
| 4 | Tokenizer drops CJK/Korean | **[REPRODUCED]** (disclosed in SPEC) | Korean/Japanese/Chinese docs produce **zero** tokens → totally unsearchable. |
| 5 | Keyword stuffing | **[REPRODUCED]** | Spam doc (`climate`×500) outranks the balanced legit article at #1. |
| 6 | Duplicate doc_id inflates `df` | **[REPRODUCED]** (API only) | Re-adding same doc_id makes `df > N`, which is mathematically impossible for a real index. |
| 6c | `df > N` → **negative IDF** | **[REPRODUCED]** (API only) | A document that *contains* the query term gets a **negative** BM25 score → ranking inversion. |
| 7 | 2 MB single token | **[REPRODUCED]** | Ingests fine but stores a single 2,000,000-char key verbatim in JSON. |
| 8 | Term explosion | **[REPRODUCED]** | 200k tiny tokens → 6.7 MB `index.json` from a 1.5 MB source (no cap on unique terms). |
| 9 | Cache lies (stale index) | **[REPRODUCED]** | Edited file (secret removed on disk) still returns the old secret; new content invisible. |
| 10 | Control chars / null bytes / broken encoding | **[REPRODUCED]** — NOT a defect | Tokenizer survives, term still found, no crash. Good. |
| 11 | Empty corpus | **[REPRODUCED]** — NOT a defect | `avgdl` div-by-zero guarded, returns `no results`. Good. |
| 12 | `--index` points at a directory | **[REPRODUCED]** | Uncaught `IsADirectoryError`; same "no load-time error handling" class as #3. |

---

## Attack 1 — INDEX DRIFT (delete source after index)  [REPRODUCED]

Scenario: index a corpus, then delete a source file without re-ingesting.

```
$ python3 search.py ingest corpus --index drift.json
$ python3 search.py query "galaxy" --index drift.json
 1.  0.9365  corpus/space.txt
$ rm corpus/space.txt
$ python3 search.py query "galaxy" --index drift.json
 1.  0.9365  corpus/space.txt        <-- still returned, identical score
$ ls corpus/space.txt
ls: cannot access 'corpus/space.txt': No such file or directory
```

Impact: results point at dead paths. Click-through / file-open would 404. The
index is the only source of truth and there is no existence/mtime check at query
time. **H-01 = REPRODUCED.**

## Attack 3 — REBUILD BLACKOUT (SIGKILL during save)  [REPRODUCED]

Root cause: `save_index` does `open(path, "w")` — this **truncates the existing
good index immediately**, then streams `json.dump`. There is no
temp-file + atomic `os.rename`. A crash/kill mid-write leaves corrupt JSON AND
the previous good index is already gone.

Real SIGKILL mid-write:

```
valid index size: 46372
killed child mid-save
size after kill: 8000
$ python3 search.py query "apple" --index rebuild2.json
json.decoder.JSONDecodeError: Unterminated string starting at: line 1 column 7983
```

Impact: a single ill-timed crash during re-index = **total search outage** with
no automatic recovery. `load_index` has no try/except, so every query raises.
**H-03 = REPRODUCED (stronger than "some docs blind" — it's all-or-nothing
blackout).**

## Attack 4 — TOKENIZER drops CJK/Korean  [REPRODUCED]

```
$ python3 search.py query "고양이" --index tok.json
no results
>>> search.tokenize("한국어 검색 테스트 고양이")
[]
>>> search.tokenize("日本語 と 中国語 のテスト 猫")
[]
```

The tokenizer regex is `[a-z0-9]+` — every non-ASCII script yields the empty
token list, so those documents are indexed with `len=0` and contribute nothing.
Disclosed in SPEC ("CJK becomes very few/large tokens"), but observed reality is
worse: **zero** tokens, not "few/large". **REPRODUCED, partially disclosed.**

## Attack 5 — KEYWORD STUFFING  [REPRODUCED]

```
poison/spam.txt  = "climate " * 500 + "buy now spam"
poison/legit.txt = balanced article mentioning climate once

$ python3 search.py query "climate" --index poison.json
 1.  0.4535  poison/spam.txt     <-- spam wins
 2.  0.3222  poison/legit.txt
```

Impact: pure term-frequency stuffing beats relevant content. BM25's `b=0.75`
length normalization **dampens** the win (0.45 vs 0.32, not 50× as raw TF would
give) so the engine partially resists — but the spam still takes #1. No spam
detection, no per-doc TF cap. **H-02 = REPRODUCED (partial: BM25 mitigates but
does not prevent).**

## Attack 6 / 6c — DUPLICATE doc_id → df > N → NEGATIVE IDF  [REPRODUCED]

`add_document` unconditionally does `index["df"][term] += 1` for every term in
every call, with **no guard against a doc_id that already exists**. Re-adding the
same id inflates `df` while `N` (= number of distinct docs) does not grow.

```
>>> for _ in range(5): add_document(idx,'0','d0','cat')
>>> finalize(idx)
N=1  df[cat]=5  df>N=True
idf = ln(1 + (N-df+0.5)/(df+0.5)) = -1.0116
>>> bm25_search(idx,'cat')
[(-1.0116, 'd0')]     <-- the ONLY doc containing 'cat' scores NEGATIVE
```

Impact: a `df` value larger than the corpus size is impossible for a correct
inverted index, and it drives IDF negative, so the matching document is
*penalized* below non-matching docs — a complete ranking inversion. **This is a
genuine data-integrity defect, not a ported security trope.**

Honesty / scope: the **pure CLI** path cannot self-trigger this — `cmd_ingest`
always calls `new_index()` and assigns a fresh sequential doc_id counter from 0,
so re-ingest is a full rebuild with unique ids. The bug is reachable through the
`add_document` API (which SPEC's own "no incremental indexing" non-goal exists to
avoid) and would fire the instant anyone wires up incremental/merge indexing on
top of this module. Tagged **[REPRODUCED] (library API), [CLAIMED] (CLI cannot
reach it today).**

## Attack 7 / 8 — UNBOUNDED TOKENS & TERMS  [REPRODUCED]

```
# 2 MB of 'aaaa...' = one token
ingested 1 docs, 1 unique terms  ; index stores a 2,000,000-char key
# 200k distinct tiny tokens
src 1.49 MB -> index.json 6.78 MB
```

Impact: no max token length and no cap on unique terms. JSON keys hold raw token
strings, so a crafted doc bloats the index well beyond source size. Not a crash,
but an index-size / memory amplification vector (whole index is loaded into RAM
per SPEC). **[REPRODUCED].**

## Attack 9 — CACHE LIES (stale index)  [REPRODUCED]

```
cache/doc.txt = "the secret password is hunter2"   (indexed)
$ python3 search.py query "hunter2"
 1. 0.2877 cache/doc.txt

# file edited on disk, secret removed, NOT re-ingested
cache/doc.txt = "this document has been sanitized"

$ python3 search.py query "hunter2"
 1. 0.2877 cache/doc.txt          <-- still returns deleted secret
$ python3 search.py query "sanitized"
no results                         <-- new real content invisible
```

Impact: the index reports content that no longer exists AND hides content that
now does. Security-relevant: "redacting" a file does not remove it from search.
**H-04 = REPRODUCED.** (Same root as H-01: index is authoritative, never
revalidated against source.)

## Attack 12 — bad `--index` path  [REPRODUCED]

`python3 search.py query x --index <a-directory>` → uncaught `IsADirectoryError`.
Minor; same missing-error-handling class as Attack 3.

---

## What did NOT break (red team negatives, recorded honestly)

- **Control chars / null bytes / `\xff\xfe` broken bytes** (Attack 10): tokenizer
  strips them, target term still found, no crash. `errors="replace"` works.
- **Empty corpus** (Attack 11): `avgdl` div-by-zero is guarded
  (`(total_len / N) if N else 0.0`); query returns `no results`.
- **Keyword stuffing is only a partial win** — BM25 length normalization is
  doing real work; this is not a naive TF engine.
