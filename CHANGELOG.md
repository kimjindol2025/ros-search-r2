# Changelog

## v0.1 (2026-06-18)

Initial PoC.

- `search.py`: stdlib-only search engine.
  - tokenizer (lowercase + `[a-z0-9]+`)
  - directory ingest (`.txt`/`.md`), single-JSON-file index
  - inverted index (postings + df), BM25 ranking
  - CLI: `ingest`, `query`, `test` / `--test`
- 13-check self-test (`--test`), all passing.
- 5 sample documents under `sample_docs/`.
- During development, two self-test FAILs caught a wrong test assumption
  (counted "cat" tokens by eye but the corpus had "cats"); the test corpus
  was corrected, not the engine. claimed != observed in action.
