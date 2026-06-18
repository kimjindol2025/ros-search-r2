# SPEC — ros-search-r2

Minimal search engine. Goal: prove the inverted-index + BM25 pipeline works
end to end with the standard library, and surface what breaks.

## Components (all minimal)

1. **Ingest** — `os.walk` a directory, read `.txt`/`.md` (configurable) as
   UTF-8 (`errors="replace"`), one document per file. No crawler/HTTP; a
   directory walk stands in for crawling.
2. **Document store** — `docs[doc_id] = {path, len}`. Raw text is not retained
   after indexing (only length, for BM25 normalization). doc_id is the
   ingest-order integer as a string.
3. **Tokenizer** — lowercase, regex `[a-z0-9]+`. No stemming, no stopwords,
   no Unicode normalization.
4. **Inverted index**
   - `postings[term][doc_id] = term_frequency`
   - `df[term] = document_frequency`
   - `N`, `avgdl` (avg doc length) computed at `finalize()`.
5. **Query** — same tokenizer applied to the query string. Terms are OR'd
   (any matching term contributes); missing terms are skipped.
6. **Ranking — BM25** (`k1=1.5`, `b=0.75`):
   - `idf = ln(1 + (N - df + 0.5)/(df + 0.5))` (the +1 keeps idf >= 0)
   - `score += idf * tf*(k1+1) / (tf + k1*(1 - b + b*dl/avgdl))`

## Persistence

Whole index serialized to one JSON file (`index.json`). Loaded fully into
memory for querying. Chosen for simplicity over scalability.

## Explicit non-goals (this round)

- No phrase queries, no boolean operators, no field search.
- No stemming/lemmatization/stopword removal.
- No incremental indexing — re-ingest rebuilds from scratch.
- No real web crawler (directory walk only).
- No snippets/highlighting in results.
- No performance, scale, or accuracy benchmarks.

## Known structural limits

- JSON index + full in-memory load won't scale to large corpora.
- Tokenizer is English/ASCII-biased: CJK text becomes very few/large tokens
  and won't be searchable in a useful way.
- Storing only doc length (not text) means no snippet generation.
