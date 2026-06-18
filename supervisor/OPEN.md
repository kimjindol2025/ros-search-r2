# OPEN — 검색엔진 도메인, 미해결·가설·충돌

> ROS 라운드 2 · 감독관(D) · 2026-06-18 · 닫는 조건 = 재공격/재현. 재현 불가 시 OPEN 유지.

## 1. 구현층 OPEN (수정 방향 있으나 미적용/미재공격)
| ID | 항목 | 증거 | 닫는 조건 |
|---|---|---|---|
| SO-01 | 비원자적 save → 전손 | SF-04·05 `[REPRODUCED]` | temp+rename(atomic) + load 무결성검사 후 SIGKILL 재공격에 옛 색인 생존 |
| SO-02 | stale/dangling (snapshot drift) | SF-01·02 `[REPRODUCED]` | query시 존재검사 또는 mtime 세대검사 후 삭제/수정본 재공격 통과 |
| SO-03 | freshness 신호 부재 | SF-03 `[OBSERVED]` | 색인 세대/원본 mtime 노출 후 stale 가시화 |
| SO-04 | health/status 표면 부재 | SF-12 `[OBSERVED]` | `verify`/`health` 추가 후 손상/부분실패 진단 가능 |
| SO-05 | 증분 색인 부재(전체 재구축) | SF-14 `[REPRODUCED]` | 증분 업서트 후 +1문서 비용이 코퍼스 크기와 무관 측정 |
| SO-06 | 토크나이저 표현 커버리지(CJK/유니코드) | SF-09 `[REPRODUCED]` | 유니코드 인식 토크나이저 후 한글 문서 검색 통과 |
| SO-07 | 바이너리/비텍스트 가드 부재 | SF-11 `[REPRODUCED]` | content-type 필터 후 garbage 토큰 0 |
| SO-08 | 무한 토큰/문서 상한 부재 | SF-10 `[REPRODUCED]` | 토큰 길이 상한 후 거대 토큰 거부/절단 |
| SO-09 | 부분실패 stderr-only(불가시) | SF-13 `[REPRODUCED]` | skip 카운터를 색인 메타/출력에 노출 |

## 2. 설계층 OPEN
| ID | 항목 | 사실 | 닫는 조건 |
|---|---|---|---|
| SO-10 | doc_id가 walk 순서 의존(불안정 식별자) | C LOW finding | 안정 식별자(경로 해시 등) 후 재색인에도 id 불변 |
| SO-11 | 랭킹 오염(스터핑) 완전 방어 미정 | SF-07·08 PARTIAL | 스팸 휴리스틱/문서품질 신호 후 스터핑 #1 탈락 측정 |

## 3. 충돌 / 범위 주의
| ID | 항목 | 상태 |
|---|---|---|
| SO-12 | **df>N negative IDF가 현 CLI로 도달 불가** | B: API재현 `[REPRODUCED]` / CLI: 매 ingest가 순차 id 전체 재구축이라 `[CLAIMED] 도달불가`. **증분/머지 색인 추가 시 발화하는 latent landmine** → 충돌 아닌 *범위 한정*. 닫는 조건=증분색인 구현 후 중복 id 주입 재현 |

## 4. HYPOTHESIS (실행 미검증)
| ID | 가설 | 검증 필요 |
|---|---|---|
| SH-01 | JSON 전체 메모리 로드가 대규모서 한계 | 대코퍼스 인제스트 후 메모리/지연 측정(현재 미측정, 추정 금지) |
| SH-02 | 동시 ingest+query 경쟁(락 없음)이 색인 손상 유발 | 동시 실행 재현 시도 |
