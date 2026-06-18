# AUDIT — ros-search-r2 (Auditor: Claude C)

Audit of A's `search.py` (stdlib BM25 inverted-index engine). I read the code and
confirmed behavior by execution. Tags: `[OBSERVED]` = run on this machine,
`[REPRODUCED]` = reproduced a specific claim/scenario, `[HYPOTHESIS]` = code-only
inference not (yet) executed.

Environment: Python 3.13.7, Linux (Termux PRoot), running as uid 0.
Note: tests that needed a non-root-readable file are noted — uid 0 bypasses
`chmod 000`, so permission-denial could not be exercised directly here.

---

## A1. Is the search result always fresh? — NO (stale-by-design)

**Finding.** The index is a frozen snapshot. After a source file changes, queries
keep returning the *old* truth until a manual full re-ingest. There is no mtime
check, no freshness signal, no "index older than source" warning.

**Evidence** `[REPRODUCED]` (isolated copy `/tmp/ros-audit`):
```
$ echo "...galaxy galaxy galaxy" >> sample_docs/space.txt    # source changed
$ python3 search.py query "galaxy"
no results          # source HAS galaxy, index does not -> stale
$ python3 search.py query "planet"
 1.  1.9804  sample_docs/space.txt   # still old content's score
```
Code: `cmd_query` -> `load_index` only reads `index.json`; nothing consults the
filesystem or mtimes. `ingest_dir` is the only writer and must be run by hand.

**severity: MEDIUM** (expected for a batch index, but no freshness signal at all
makes silent staleness invisible) — `[design]` `[staleness]`

---

## A2. Are index and store separated / kept consistent? — SEPARATED, NOT RECONCILED

**Finding.** `index.json` and the source tree are fully decoupled. Only `path` and
token `len` are stored (raw text is dropped, per SPEC). Nothing reconciles them, so
a deleted/moved source yields a **dangling result**: a path that no longer exists,
returned with a confident score.

**Evidence** `[REPRODUCED]`:
```
$ rm sample_docs/space.txt          # source gone
$ python3 search.py query "planet"
 1.  1.9804  sample_docs/space.txt   # returns a path that is now 404 on disk
$ ls sample_docs/space.txt
ls: cannot access 'sample_docs/space.txt': No such file or directory
```
Because text is not retained, the result is also un-openable for snippets — the
consumer must re-read the (possibly missing) file. `.gitignore` excludes
`index.json`, so the index is never committed: a fresh checkout has source but no
index, and `query` crashes (see A5) until someone re-ingests. That is the only
"consistency" mechanism — rebuild from scratch.

**severity: MEDIUM** — `[design]` `[consistency]` `[dangling-result]`

---

## A3. Does one failure fail the whole ingest? — NO (graceful skip) ... but silent

**Finding.** A single unreadable file does **not** abort ingest. `ingest_dir`
wraps `open().read()` in `try/except (OSError, UnicodeError)`, prints a `skip ...`
line to **stderr**, and continues. Good docs survive.

**Evidence** `[REPRODUCED]` (broken symlink -> caught `FileNotFoundError`):
```
$ python3 search.py ingest docs --ext txt
skip docs/broken.txt: [Errno 2] No such file or directory: 'docs/broken.txt'
ingested 2 docs, 6 unique terms, avgdl=3.0 -> index.json
$ python3 search.py query "alpha"; python3 search.py query "zeta"
 1.  0.6931  docs/a.txt
 1.  0.6931  docs/z.txt        # both good docs indexed; exit 0
```

**Two real weaknesses behind the graceful surface:**

1. **The failure is not recorded.** The skip goes to stderr and vanishes. The
   index (and the stdout "ingested N docs" line) cannot tell you that K files were
   dropped. No `skipped` count, no manifest. (ties into A5.)

2. **Binary / non-text pollution.** There is no content-type or binary guard.
   `errors="replace"` means a binary file is "successfully" read and tokenized into
   garbage. `[REPRODUCED]`: a 2 KB random-bytes `.txt` produced **363 tokens / 129
   unique terms** and pushed `avgdl` from ~3 to **122.7**, distorting BM25
   length-normalization for *every* query in that index:
   ```
   N docs: 3   unique terms: 129
   1 docs/binary_b.txt len= 363      # garbage doc dominates avgdl
   ```

**severity: LOW** for the abort question (it does not abort);
**MEDIUM** for silent-skip + binary-pollution — `[robustness]` `[observability]`
`[input-validation]`

---

## A4. O(N^2) or non-linear hotspot? — NO O(N^2); but every re-index is a full rebuild

**Finding.** Indexing is ~linear in total tokens. `add_document` is O(unique terms
in doc); `finalize` is O(N); `bm25_search` is O(sum of postings-list lengths for
query terms) + one sort. No nested per-document loops anywhere.

**Evidence** `[OBSERVED]` (synthetic corpus, 50 tokens/doc):
```
N=500   ingest 0.421 s
N=1000  ingest 0.755 s
N=2000  ingest 1.349 s     # ~1.8x per doubling -> near-linear, no O(N^2)
query "alpha beta gamma" @ N=2000: 0.111 s
```

**The real cost is structural, not asymptotic: no incremental update.**
`ingest_dir` always calls `new_index()`, so adding/changing one file forces a
rebuild of the entire corpus.

**Evidence** `[REPRODUCED]`:
```
ingest 2000:               1.372 s
re-ingest after +1 doc:    1.592 s    # cost to add 1 doc == reindex all 2001
```
Plus: the whole index is `json.load`-ed into memory for every query (SPEC
acknowledges this) — query startup is O(index size) regardless of result size.

**severity: MEDIUM** (operational scaling cliff, not a correctness bug; SPEC owns
the "no incremental" non-goal) — `[scalability]` `[operational]`

---

## A5. Does health/status tell the truth? — NO STATUS EXISTS; corruption = crash

**Finding.** There is **no** `health`/`status`/`stats`/`verify` command. The only
self-report is the one-line stdout after ingest (`ingested N docs, M terms,
avgdl=...`), which omits skipped files and cannot detect a stale or corrupt index.
A damaged or missing index is not reported — it throws an uncaught traceback.

**Evidence** `[OBSERVED]`:
```
$ python3 search.py --help        # subcommands: {ingest, query, test}  -- no status
```
`[REPRODUCED]` corrupt index (simulating a crash mid-`save_index`, which is
non-atomic `open(path,"w")` -> truncate-then-write):
```
$ python3 search.py query "alpha" --index corrupt.json
...
json.decoder.JSONDecodeError: Expecting value: line 1 column 45 (char 44)   # uncaught
```
`[REPRODUCED]` missing index:
```
$ python3 search.py query "alpha" --index does_not_exist.json
...
FileNotFoundError: [Errno 2] No such file or directory: 'does_not_exist.json'  # exit 1, traceback
```
`load_index` has no try/except and no schema/integrity check. `save_index` is not
atomic (no temp-file + `os.replace`), so an interrupted save leaves a corrupt
`index.json` that the next query cannot diagnose — only crash on.

**severity: HIGH** — an engine that cannot report its own corruption/partial-state
and crashes raw is the most dangerous gap for an operator. `[observability]`
`[reliability]` `[durability]`

---

## Other findings (not in the 5 questions)

- **doc_id is walk-order-volatile, not a stable identity.** `[REPRODUCED]` doc_id
  `"1"` was `m.txt` in one run and `aaa.txt` after adding a file. Internally
  consistent because the index is rebuilt wholesale, but any external reference to
  a doc_id is meaningless across re-ingests. `[design]` `[identity]`
- **Empty corpus is safe.** `[REPRODUCED]` `ingest empty` -> `N=0, avgdl=0.0`,
  `query` -> `no results`, no divide-by-zero (guards: `if N else 0.0` in
  `finalize`, `avgdl or 1.0` in `bm25_search`). `[robustness]` (positive)
- **BM25 idf floor is correct.** `[OBSERVED]` `idf = ln(1 + (N-df+0.5)/(df+0.5))`
  stays >= 0 even for a term in all docs (N=df -> ~0.087 at N=5, ~0.0005 at
  N=1000), so ubiquitous terms contribute a tiny positive amount instead of going
  negative. Matches SPEC's stated rationale. `[correctness]` (positive)
- **`save_index` non-atomic.** Already noted in A5; flagged separately as a concrete
  fix target: temp file + `os.replace`. `[durability]`

---

## Severity roll-up

| sev | item |
|-----|------|
| HIGH | A5 no health/status; corrupt & missing index crash with raw traceback; non-atomic save |
| MEDIUM | A1 silent staleness (no freshness signal) |
| MEDIUM | A2 dangling results to deleted/moved sources; index uncommitted (gitignored) |
| MEDIUM | A3 binary/non-text pollution of index + skips only logged to stderr |
| MEDIUM | A4 full rebuild on any change (no incremental); whole index loaded per query |
| LOW | doc_id volatility across re-ingests |
| (good) | partial-failure does NOT abort ingest; empty-corpus safe; idf floor correct |
