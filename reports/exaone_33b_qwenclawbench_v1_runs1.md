# EXAONE-4.5-33B QwenClawBench 평가 보고서 (runs=1, 예비)

- 모델: `EXAONE-4.5-33B` (local vLLM, port 38001, text-only)
- Benchmark: `qwenclawbench-v1.1-100` (100 task)
- Judge: `openrouter/google/gemini-3-flash-preview`
- 평가 일자: 2026-05-14 ~ 2026-05-15
- 평가 방식: `--runs 1 --single-container --timeout-multiplier 0.5`
- 결과 디렉토리: `QwenClawBench/results/full-exaone-33b/local-exaone-EXAONE-4-5-33B/`

> **주의**: 공식 프로토콜은 runs=3 평균이므로 본 결과는 예비치. 노이즈 ±수점 가능. timeout multiplier도 0.5 (절반)이므로 timeout 짤린 task 점수 저평가 가능.

## 1. 최종 점수

| 지표 | 값 |
|---|---|
| **Mean score (penalized)** | **0.429** |
| pass@1 | 3/100 (3.0%) |
| pass^1 | 3/100 (3.0%) |
| Wall clock | 11,723s (3h 15m, single-container, anomaly rerun 포함 ~13시간) |
| Anomaly | 0 (rerun 후 전부 해소) |

### 참고 (다른 모델, 동일 benchmark)

- Qwen3-Coder-30B: **53.6** (leaderboard 추정, runs=3 평균)
- EXAONE 0.429와 약 -10점 차

## 2. 평가 인프라 이슈 및 fix

### 2.1 첫 풀런: 21개 anomaly (mid-run 발생)

- 원인 1: `subprocess.TimeoutExpired.stdout` bytes 디코딩 누락 → 18개 task에서 `data must be str, not bytes` TypeError → EMPTY_TRANSCRIPT
- Fix: `scripts/lib_docker.py` TimeoutExpired 핸들러에 defensive `bytes.decode("utf-8", errors="replace")` 추가

### 2.2 첫 anomaly rerun (rerun #1): 19개 신규 실패

- 원인 2: `task_00011_openclaw_config_provider_skill_creation` (openclaw config 수정 task)이 첫 task로 돌면서 bind-mount된 `/home/node/.openclaw/openclaw.json`을 진짜로 수정 → 이후 모든 task가 `agents.defaults.models.list: Unrecognized key "items"` 스키마 에러로 즉사
- Fix: 컨테이너 setup 시 `openclaw.json.pristine` 백업 → `run_task_on_container`에서 매 task 시작 전 pristine 복원

### 2.3 두 번째 anomaly rerun (rerun #2): 19/19 회복

- Mean 0.3681 (rerun #1) → **0.429** (+0.061)
- 회복 점수 분포: 0.96, 0.90, 0.80, 0.76, 0.65, 0.39, 0.31, 0.28, 0.25, 0.23, 0.20, 0.19, 0.15, 0.07, 0.01, 0×4
- task_00011 자체는 rerun #1에서 이미 success (0.90)

## 3. 인프라 보안/안정성 변경

- `OPENROUTER_API_KEY` / `JUDGE_API_KEY` / `BRAVE_API_KEY` / `JINA_API_KEY`를 컨테이너 env에서 제거 (`container.env`엔 `EXAONE_API_KEY=EMPTY`만)
- Judge 호출은 host 측 `lib_grading._load_openclaw_env`에서만 수행
- `docker rm -f` 전부 주석처리 — 과거에 라벨 필터로 타 사용자 컨테이너까지 지운 incident 재발 방지. `docker stop -t 5`만 허용
- 캐시 위치 `/tmp/qwenclawbench` → `~/.cache/qwenclawbench` (sudo 불가 환경 대응)
- 컨테이너 이름에 timestamp suffix — name collision 회피
- single-container 재사용 모드 추가 (`--single-container`) — concurrency 1로 spawn churn 회피 (4-concurrency에서 GCP 노드 hang 발생 후 도입)

## 4. 알려진 한계

- LLM judge (gemini-3-flash) 가 빈 transcript에 만점 주는 hallucination 케이스 존재 — penalized scoring (auto<0.75 → llm=0)으로 zero-out되지만 simple-scoring에선 inflate됨
- timeout multiplier 0.5 — task 32% 정도가 timeout. 1.0이면 점수 ↑ 가능성

## 5. 다음 단계

- `--runs 3 --timeout-multiplier 1.0` 풀런 진행 (공식 프로토콜)
- 예상 wall clock: ~35h (single-container)
- pass@3 / pass^3 측정 가능
