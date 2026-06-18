# REFUTED — my own hypotheses that execution disproved

Per the discipline (claimed != observed; refute your own gas guesses). Each item is
something I suspected from reading the code, then **disproved by running it**.

---

## R1. "One broken/permission-denied file will abort the whole ingest" — REFUTED

**My hypothesis** `[HYPOTHESIS]`: a single unreadable file would throw and kill the
walk, losing the whole batch (classic crawler footgun).

**Disproof** `[REPRODUCED]`: `ingest_dir` wraps the read in
`try/except (OSError, UnicodeError)`, prints `skip ...` to stderr, and continues.
```
$ python3 search.py ingest docs --ext txt
skip docs/broken.txt: [Errno 2] No such file or directory: 'docs/broken.txt'
ingested 2 docs, 6 unique terms, avgdl=3.0 -> index.json   # other docs survived, exit 0
```
Ingest is fault-tolerant per file. (The residual weakness is that the skip is
*silent* beyond stderr — but the abort hypothesis itself is false.)

---

## R2. "Indexing is O(N^2) / has a non-linear hotspot" — REFUTED

**My hypothesis** `[HYPOTHESIS]`: re-building df/postings might re-scan documents or
sort per document, giving super-linear growth.

**Disproof** `[OBSERVED]`: timed 500/1000/2000 docs ->
0.42s / 0.76s / 1.35s, ~1.8x per doubling = near-linear. Code review confirms:
`add_document` is O(unique terms), `finalize` is one O(N) pass, `bm25_search` walks
only the queried postings lists + one final sort. No nested doc loops.
(The genuine cost is *full rebuild on every change*, an operational issue, not an
asymptotic one — so I corrected my framing from "O(N^2)" to "no incremental".)

---

## R3. "Empty corpus or avgdl=0 will divide-by-zero crash" — REFUTED

**My hypothesis** `[HYPOTHESIS]`: BM25 divides by `avgdl`; an empty index (N=0,
avgdl=0) would crash on the first query.

**Disproof** `[REPRODUCED]`:
```
$ python3 search.py ingest empty --index e.json
ingested 0 docs, 0 unique terms, avgdl=0.0 -> e.json
$ python3 search.py query "x" --index e.json
no results        # no crash
```
Guarded in two places: `finalize` uses `(total_len/N) if N else 0.0`, and
`bm25_search` uses `avgdl = index["avgdl"] or 1.0`. A handled this edge.

---

## R4. "The +1 idf will let stopword-like ubiquitous terms produce negative scores"
— REFUTED

**My hypothesis** `[HYPOTHESIS]`: classic BM25 idf `ln((N-df+0.5)/(df+0.5))` goes
negative when df > N/2; I suspected A's variant might too, harming ranking.

**Disproof** `[OBSERVED]`: A uses `ln(1 + (N-df+0.5)/(df+0.5))`. For a term in all
docs (df=N) it is +0.087 at N=5 and +0.0005 at N=1000 — always >= 0, exactly as
SPEC claims. My suspicion was wrong; the `+1` is a deliberate, correct floor.

---

**Lesson:** my initial read flagged four "likely bugs"; execution refuted all four.
The actual problems live elsewhere (health/observability, staleness signal,
dangling results, binary pollution) — found only by running adversarial scenarios,
not by reading the happy path.
