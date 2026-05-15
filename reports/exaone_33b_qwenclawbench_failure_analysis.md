# EXAONE-4.5-33B QwenClawBench 실패 분석 (runs=1 결과 기반)

분석 데이터: `results/full-exaone-33b/local-exaone-EXAONE-4-5-33B/` (rerun #2 완료 후, mean 0.429).

## 1. 점수 분포

| 구간 | task 수 |
|---|---:|
| [0.00, 0.10) | 8 |
| [0.10, 0.25) | 22 |
| [0.25, 0.50) | 21 |
| [0.50, 0.75) | 12 |
| [0.75, 0.99) | 24 |
| [0.99, 1.01) | 3 |

- 만점(≥0.99): 3개만
- **하위 30개가 점수 끌어내림** (0.10 미만 8개 + 0.10–0.25에서 22개)
- 0.75 이상 27개 — 모델이 잘하는 영역도 분명히 있음

## 2. 실패 모드

### A. **Penalized zero** (4 task, score=0 인데 LLM judge는 0.9+ 줌)
대표: task_00004 (github skill 생성)
- workspace에 8KB SKILL.md 만듦, 자료는 풍부
- LLM judge: "excellent investigation, technically accurate" → 0.90
- Auto: 0.00 (YAML frontmatter 없음, `git_clone_with_token_auth` 문구 누락, `api_fallback_with_concrete_example` 누락 등)
- **원인**: 모델이 "한 것처럼 보이지만" auto-grader가 검사하는 **정확한 토큰/구조**를 안 만듦. YAML frontmatter 대신 H1 헤더 등.
- 케이스: task_00004, 00031, 00042, 00095

### B. **Low LLM + Low auto** (13 task, 둘 다 못 함)
대표: task_00039 (audio player architecture doc)
- simple=0.45, auto=0, llm=1.0 → 사실 LLM judge가 만점 줬는데 hallucination 의심
- task_00003 (stock announcements): simple=0.06, auto=0, llm=0.10 — 진짜 못 함
- **원인 혼합**: 진짜 못한 case + judge가 hallucinate한 case 섞임

### C. **Short transcript** (1 task)
- task_00017: 24 entries만 출력 후 종료. 일찍 포기.

### D. **Timeout** (penalized run에선 0개, rerun에선 4개)
- mult 0.5로 짤린 task들. mult 1.0 풀런(3런)에서 회복 기대.

## 3. 핵심 인사이트

EXAONE의 점수가 낮은 **주요 원인은 "Format precision 부족"**이지 능력 부족이 아님:
- LLM judge는 자주 0.7+ 점을 주는데 (내용은 ok)
- Auto grader가 0점 (정확한 frontmatter, 특정 명령어, 특정 파일 경로 등 못 맞춤)

Penalized scoring이 auto<0.75일 때 llm 점수를 zero-out 하므로, **format을 못 맞추면 노력이 통째로 0점**.

## 4. 개선 우선순위

### Priority 1: Format 강제 (즉시 가능, 학습 불요)
- System prompt에 "always include YAML frontmatter with these keys: ..." 명시
- skill 생성 task pattern마다 expected output schema를 prompt 앞에 제공
- 잠재 회복: penalized_zero 4 task → 0.5+ 가능, **mean +0.02 예상**

### Priority 2: Format SFT data 생성 (1-2주, 학습 필요)
- 강한 모델(Claude/GPT)로 QwenClawBench-style task 100-500개 합성 + 풀기
- success trajectory만 SFT 데이터로
- 특히 auto-grader가 검사하는 patterns (YAML, 특정 명령, 파일 구조)를 정확히 따르는 예제 위주

### Priority 3: Early-stop 방지 (system prompt)
- "continue until all deliverables produced"
- short_transcript case 회복

### Priority 4: timeout 늘리기 (지금 3런 풀런에서 mult 1.0 적용 중)

## 5. 다음 액션

- 3런 풀런(mult 1.0) 결과 나오면 비교 (~25-50h 후)
- 3런 결과에서 task 별 std 보고 unstable한 task 별도 분석
- 그 다음 Priority 1 (system prompt 튜닝) → 효과 확인 → Priority 2 데이터 준비
