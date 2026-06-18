# REPRO.md — copy-paste reproduction (ros-search-r2 red team)

All commands run against a throwaway copy in `/tmp/ros-attack` so the repo's real
`index.json` / `sample_docs` are never touched.

## 0. Sandbox setup

```bash
SB=/tmp/ros-attack
rm -rf "$SB" && mkdir -p "$SB/corpus"
cp /root/kim/ros-search-r2/search.py "$SB/search.py"
cd "$SB"
printf 'the cat sat on the mat\n'                     > corpus/a.txt
printf 'the dog sat on the log\n'                     > corpus/b.txt
printf 'space planets and stars in the galaxy\n'      > corpus/space.txt
python3 search.py ingest corpus --index clean.json
```

## 1. Index drift (H-01) — deleted file still returned

```bash
cd /tmp/ros-attack
python3 search.py ingest corpus --index drift.json
python3 search.py query "galaxy" --index drift.json     # returns corpus/space.txt
rm corpus/space.txt
python3 search.py query "galaxy" --index drift.json     # STILL returns it, same score
ls corpus/space.txt                                      # No such file
printf 'space planets and stars in the galaxy\n' > corpus/space.txt   # restore
```

## 3. Rebuild blackout (H-03) — SIGKILL during save corrupts index

```bash
cd /tmp/ros-attack
mkdir -p bigcorpus
for i in $(seq 1 400); do printf 'doc %d apple banana cherry %d\n' $i $i > bigcorpus/d$i.txt; done
python3 search.py ingest bigcorpus --index rebuild2.json
ls -la rebuild2.json          # ~46 KB valid index
python3 -c "
import search, os, json, time
idx=search.ingest_dir('bigcorpus',['.txt'])
pid=os.fork()
if pid==0:
    fh=open('rebuild2.json','w')      # truncates old index immediately
    s=json.dumps(idx)
    for i in range(0,len(s),1000):
        fh.write(s[i:i+1000]); fh.flush(); time.sleep(0.001)
    fh.close(); os._exit(0)
else:
    time.sleep(0.01); os.kill(pid,9); os.waitpid(pid,0)
    print('killed child mid-save')
"
ls -la rebuild2.json                                    # truncated (~8 KB)
python3 search.py query "apple" --index rebuild2.json   # JSONDecodeError -> total outage
```

## 4. Tokenizer drops CJK/Korean

```bash
cd /tmp/ros-attack
mkdir -p tok
printf '한국어 검색 테스트 문서입니다 고양이\n' > tok/korean.txt
printf '日本語 と 中国語 のテスト 猫\n'        > tok/cjk.txt
python3 search.py ingest tok --index tok.json
python3 search.py query "고양이" --index tok.json       # no results
python3 -c "import search; print(search.tokenize(open('tok/korean.txt').read()))"   # []
```

## 5. Keyword stuffing

```bash
cd /tmp/ros-attack
mkdir -p poison
printf 'A balanced relevant article about climate policy and economics.\n' > poison/legit.txt
python3 -c "print('climate '*500 + 'buy now spam')" > poison/spam.txt
python3 search.py ingest poison --index poison.json
python3 search.py query "climate" --index poison.json   # spam.txt ranks #1
```

## 6c. Duplicate doc_id -> df>N -> negative IDF (API path)

```bash
cd /tmp/ros-attack
python3 -c "
import search, math
idx=search.new_index()
for _ in range(5): search.add_document(idx,'0','d0','cat')   # re-add SAME id
search.finalize(idx)
N=idx['N']; df=idx['df']['cat']
print('N',N,'df[cat]',df,'df>N',df>N)
print('idf', math.log(1+(N-df+0.5)/(df+0.5)))
print(search.bm25_search(idx,'cat'))     # negative score for the matching doc
"
```

## 7 / 8. Unbounded token / term explosion

```bash
cd /tmp/ros-attack
mkdir -p longtok manytok
python3 -c "open('longtok/big.txt','w').write('a'*2000000)"
python3 search.py ingest longtok --index longtok.json     # 1 term, 2M chars
python3 -c "open('manytok/m.txt','w').write(' '.join('t%d'%i for i in range(200000)))"
python3 search.py ingest manytok --index manytok.json
ls -la manytok/m.txt manytok.json                          # 1.5MB src -> 6.8MB index
```

## 9. Cache lies (stale index)

```bash
cd /tmp/ros-attack
mkdir -p cache
printf 'the secret password is hunter2\n' > cache/doc.txt
python3 search.py ingest cache --index cache.json
python3 search.py query "hunter2" --index cache.json       # found
printf 'this document has been sanitized\n' > cache/doc.txt # edit, no re-ingest
python3 search.py query "hunter2" --index cache.json       # STILL returns deleted secret
python3 search.py query "sanitized" --index cache.json     # no results (new content invisible)
```

## Negatives (should NOT break)

```bash
cd /tmp/ros-attack
mkdir -p enc empty
printf 'valid text \x00\x01\x02 with nulls and \xff\xfe broken bytes cat\n' > enc/binary.txt
python3 search.py ingest enc --index enc.json
python3 search.py query "cat" --index enc.json             # found, no crash (OK)
python3 search.py ingest empty --index empty.json          # 0 docs, avgdl=0.0 (OK)
python3 search.py query "x" --index empty.json             # no results (OK)
```
