# ros-search-r2

Minimal search engine PoC. Standard-library Python 3 only, no dependencies.

Pipeline: directory ingest -> document store -> tokenizer -> inverted index
-> query -> BM25 ranking. The index is persisted as a single JSON file.

This is a proof-of-concept to show **what works and what breaks**, not a product.

## Requirements

- Python 3 (developed/run on 3.13). Standard library only.

## Usage

Run the self-tests (in-memory, no files needed):

```
python3 search.py --test
```

Index a directory (defaults to `.txt` and `.md` files), then query:

```
python3 search.py ingest sample_docs
python3 search.py query "python machine learning"
python3 search.py query "tomato basil"
python3 search.py query "planet"
```

Options:

- `ingest <dir> [--ext txt md ...] [--index index.json]`
- `query "<text>" [--top N] [--index index.json]`

## Verified behavior (observed, actually run)

These outputs were produced by running the commands above on this machine:

```
$ python3 search.py ingest sample_docs
ingested 5 docs, 83 unique terms, avgdl=26.0 -> index.json

$ python3 search.py query "python machine learning"
 1.  3.8851  sample_docs/ml.md
 2.  3.2551  sample_docs/python.md

$ python3 search.py query "tomato basil"
 1.  2.1572  sample_docs/garden.txt
 2.  1.7211  sample_docs/cooking.txt

$ python3 search.py query "planet"
 1.  1.9804  sample_docs/space.txt

$ python3 search.py query "nonexistentword"
no results
```

Self-test: 13/13 PASS (`python3 search.py --test`).

## Not done / known limits

See `SPEC.md` for the full list. Short version: no stemming, no stopwords,
no phrase/boolean queries, whole index loaded into memory, no incremental
update, English-style tokenizer only. **No performance claims** — never
benchmarked.
