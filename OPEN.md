# OPEN.md — unresolved / residual risk (ros-search-r2 red team)

Ranked by severity. "Severity" is the red team's judgement; these are findings,
not fixes (A owns the code).

## High

1. **Non-atomic index write = single-crash total outage** (Attack 3).
   `save_index` truncates the live index before writing the new one, with no
   temp-file + `os.rename`, and `load_index` has no error handling. One crash
   during re-index destroys the only copy AND leaves an unloadable file. Residual
   risk: every query fails until a human notices and re-ingests. Affects any
   long-running deployment. *Reproduced.*

2. **Index never revalidated against source = drift + stale lies**
   (Attacks 1 & 9, hypotheses H-01 and H-04). The index is authoritative and is
   never checked against file existence, mtime, or content at query time. Deleted
   files are still returned; edited files return old (possibly sensitive) content
   and hide new content. Residual risk: "delete/redact a file" does not remove it
   from search results. No mtime stamp stored, so staleness is undetectable.
   *Reproduced.*

## Medium

3. **`df` integrity has no invariant** (Attacks 6 / 6c). `add_document` blindly
   does `df[term] += 1` with no duplicate-doc_id guard, allowing `df > N`, which
   pushes IDF negative and inverts ranking. Not reachable from today's CLI
   (always full rebuild with fresh ids) but a latent landmine: the first
   incremental/merge-indexing feature added on top of this module triggers it.
   No assertion or `finalize`-time check (e.g. `assert df[t] <= N`) exists.
   *Reproduced via API; CLI-unreachable today.*

4. **Unbounded token length and term count** (Attacks 7 / 8). No max token
   length, no cap on unique terms. Raw token strings are JSON keys, so a crafted
   doc amplifies index size (1.5 MB source -> 6.8 MB index; a 2 MB single token
   stored verbatim). With "whole index loaded into RAM" (SPEC), this is a memory
   amplification vector. *Reproduced* (no crash observed at these sizes; OOM at
   larger scale is *[CLAIMED]*, not pushed to failure).

## Low / disclosed

5. **CJK/Korean unsearchable** (Attack 4). `[a-z0-9]+` yields zero tokens for
   non-Latin scripts. Disclosed in SPEC as a known limit; reproduced. Residual
   risk only if anyone assumes the SPEC overstates ("few/large tokens" — reality
   is *zero*).

6. **Spam/keyword-stuffing only partially mitigated** (Attack 5). BM25 length
   normalization dampens but does not prevent stuffed docs from ranking #1. No
   spam heuristics, no per-doc TF cap. Acceptable for a PoC; flagged for any
   real corpus with adversarial authors.

7. **`--index` pointing at a directory / unreadable path** (Attack 12) raises an
   uncaught exception. Cosmetic; same root as #1 (no load error handling).

## Not pursued / out of scope this round

- True OOM / wall-clock DoS at very large scale — only amplification *shape* was
  shown, not a forced crash. Marked *[CLAIMED]*.
- Concurrency: two simultaneous `ingest` writers racing on the same
  `index.json`. Not tested; non-atomic write (#1) suggests it would corrupt, but
  *unverified*.
- Link/document-spam ranking (PageRank-style) — N/A: this engine has no link
  graph, ranking is pure BM25, so that class of attack does not apply.

## Honesty notes

- Hypotheses H-01..H-04 came from a security domain. Verdict after actually
  running against this search engine: **H-01 yes, H-02 partial, H-03 yes (and
  worse — full blackout, not partial blindness), H-04 yes.** None were imported
  without reproduction.
- The strongest *search-engine-specific* defect (not a ported security trope) is
  the **df>N negative-IDF ranking inversion** (#3) — a correctness bug in the
  index math itself.
