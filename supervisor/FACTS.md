# FACTS — 검색엔진 도메인, 실측 확인 사실만

> ROS 라운드 2 · 감독관(D) 취합 · 2026-06-18 · 출처 A(builder)/B(red team)/C(auditor)/X(교차).
> 태그: `[OBSERVED]`·`[REPRODUCED]`·`[REJECTED]`. `[HYPOTHESIS]/[OPEN]`은 OPEN.md.
> 대상: A의 `search.py`(stdlib BM25, index.json 직렬화, 커밋 7b2f145). B는 /tmp 사본서 공격(원본 불변), C는 코드+/tmp 실행.

## 1. 색인-진실 분리 (Snapshot Drift)
| ID | 사실 | 증거 | 태그 | 출처 |
|---|---|---|---|---|
| SF-01 | 원본 삭제 후 재색인 전까지 색인이 **죽은 경로를 만점으로 반환** | `rm space.txt` → `query planet` → 여전히 `sample_docs/space.txt` | `[REPRODUCED]` | B·C 독립수렴 |
| SF-02 | 원본 수정 후 색인은 **옛 내용 반환 + 새 내용 미반영** | 파일에서 secret 삭제 → `query hunter2` 여전히 그 파일 / `query sanitized` no results | `[REPRODUCED]` | B·C 독립수렴 |
| SF-03 | 최신성/freshness 신호가 코드에 **전무** — 사용자가 stale을 알 길 없음 | 색인에 mtime/세대 없음, query 시 존재검사 없음 | `[OBSERVED]` | C |

## 2. 재색인 원자성 (Rebuild Blackout)
| ID | 사실 | 증거 | 태그 | 출처 |
|---|---|---|---|---|
| SF-04 | `save_index`가 비원자적(`open(w)`가 라이브 색인 먼저 truncate) → 저장 중 SIGKILL = **색인 전손** | 46372B → kill → 8000B 잘림 | `[REPRODUCED]` | B |
| SF-05 | `load_index`에 무결성/try 없음 → 손상 색인 = **모든 query가 raw traceback 크래시** | `JSONDecodeError`, 옛 정상본은 이미 파괴(무복구) | `[REPRODUCED]` | B·C 수렴 |

## 3. 랭킹 정합성 (검색엔진 고유)
| ID | 사실 | 증거 | 태그 | 출처 |
|---|---|---|---|---|
| SF-06 | **df>N 불변식 위반 → IDF 음수 → 랭킹 역전**(해당 단어 포함 문서가 음수 점수) | 중복 doc_id 5회 add → `df=5,N=1` → `idf=-1.0116`, 유일 매치 문서가 음수 | `[REPRODUCED]`(API) | B |
| SF-07 | 키워드 스터핑이 #1 차지(랭킹 오염) | `climate`×500 스팸이 균형 문서 제침 | `[REPRODUCED]` | B |
| SF-08 | 단 BM25 length-norm(`b=0.75`)이 스터핑을 **부분 완화**(0.45 vs 0.32, 자릿수 차 아님) | 점수 비교 | `[REPRODUCED]` | B |

## 4. 입력/토크나이저
| ID | 사실 | 증거 | 태그 | 출처 |
|---|---|---|---|---|
| SF-09 | 토크나이저 `[a-z0-9]+` → **CJK/한글 0토큰 = 검색 불가** | 한글 문서 인제스트 → 토큰 0 | `[REPRODUCED]` | B (SPEC도 공개) |
| SF-10 | 무한 길이 토큰/문서 그대로 저장(1.5MB src → 6.8MB 색인) | 2MB 단일 토큰 verbatim | `[REPRODUCED]` | B |
| SF-11 | 바이너리/비텍스트 파일이 색인 오염(363 garbage 토큰, avgdl 3→122.7) | binary ingest | `[REPRODUCED]` | C |

## 5. 운영/관측
| ID | 사실 | 증거 | 태그 | 출처 |
|---|---|---|---|---|
| SF-12 | **health/status 서브커맨드 자체가 없음** — 엔진이 자기 상태(손상·stale·부분실패)를 보고 못 함 | 서브커맨드 = {ingest,query,test}뿐 | `[OBSERVED]` | C |
| SF-13 | 부분 실패는 **graceful skip(좋음)**이나 stderr-only라 손실 불가시 | 깨진 symlink → skip, `ingested 2`, exit 0 | `[REPRODUCED]` | C |
| SF-14 | 모든 변경 = **전체 재색인**(증분 없음), query마다 전체 색인 메모리 로드 | +1 문서 → full 1.6s 재구축 | `[REPRODUCED]` | C |

## 6. 반증된 주장 (claimed였으나 실측이 뒤집음)
| ID | 반증된 가설 | 반증 증거 | 태그 | 출처 |
|---|---|---|---|---|
| SF-15 | "한 파일 실패가 ingest 전체 중단" | try/except graceful skip, 정상 문서 생존 | `[REJECTED]` | C(R1 자기반증) |
| SF-16 | "색인이 O(N²)" | 500/1000/2000 → 0.42/0.76/1.35s ≈ 선형 | `[REJECTED]` | C(R2 자기반증) |
| SF-17 | "빈 코퍼스 avgdl=0 div-by-zero 크래시" | `if N else 0.0`·`avgdl or 1.0` 가드 존재 | `[REJECTED]` | C(R3 자기반증) |
| SF-18 | "흔한 단어 +1 idf도 음수" | N=5서 +0.087 유지(의도적 floor) | `[REJECTED]` | C(R4 자기반증) |
| SF-19 | "제어문자/null/깨진바이트가 크래시 유발" | 생존, 텀 검색됨, no crash | `[REJECTED]`(=결함아님) | B |

## 7. 교차검증 메타 사실
| ID | 사실 | 증거 | 출처 |
|---|---|---|---|
| SF-20 | A의 **모든 명시 주장**(self-test 13/13, README 점수)은 byte-for-byte 재현 — claimed≠observed 모순 0 | C 전수 확인 | C |
| SF-21 | 모든 약점은 A가 **언급 안 한 운영 갭**(stale·health·atomicity)에 있음, 거짓 주장엔 없음 | C 메타 | C |
