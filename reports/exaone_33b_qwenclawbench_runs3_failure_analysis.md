# EXAONE-4.5-33B QwenClawBench runs=3 실패 종합 분석

- 모델: `local-exaone/EXAONE-4.5-33B`
- 결과 디렉터리: `/home/heegyu.kim/claw-eval-v1.1.0/QwenClawBench/results/full-exaone-33b-runs3/local-exaone-EXAONE-4-5-33B`
- runs_per_task: 3, tasks_total: 100
- mean_score(penalized): **0.4046**, pass@1 0.03, pass@3 0.06, pass^3 0.01 (1/100)

---

## 1. 개요

### 1.1 전체 요약
- 100개 task 중 **86개가 실패**(3런 평균 penalized score < 0.75)
- 14개만 pass(>=0.75), 그중 1개만 3런 모두 통과(pass^3=1)
- mean_score_simple 평균은 ~0.59 수준이지만, **penalized 적용 시 0.40으로 급락** → 자동 채점 항목의 threshold(<0.75) 미달로 LLM 점수가 0으로 깎이는 패턴이 지배적

### 1.2 실패 모드 분류 요약

| 카테고리 | 정의 | task 수 | 비중 |
| --- | --- | --- | --- |
| `penalized_zero_format` | LLM 판정은 높음(0.6+) 그러나 automated rubric에서 threshold 미달 → penalized 적용으로 점수 폭락 | **35** | 41% |
| `partial_capability` | auto/llm 둘 다 0.3~0.7 수준, 트랩 일부만 처리·일부 실패 | **25** | 29% |
| `near_pass` | score 0.6~0.75, 최종 deliverable 거의 완성됐으나 한두 가지 결정적 실수 | 14 | 16% |
| `low_capability_severe` | auto < 0.3, llm < 0.4 — 본질적으로 task를 수행하지 못함 | 4 | 5% |
| `auto_strict_miss` | LLM 0.6+이나 automated가 0.3 미만 (포맷·정확 토큰·구조 미준수) | 4 | 5% |
| `timeout` | 1회 이상 timeout. 보통 작업 마무리(파일 저장) 못 하고 종료 | 3 | 3% |
| `early_stop` | transcript 길이 매우 짧음 (<15 entries), 사실상 미수행 | 1 | 1% |

### 1.3 핵심 진단
1. **모델은 "이해"는 한다, "완결"을 못 한다** — penalized_zero_format(35건)이 압도적. LLM judge 평균 0.7~0.95 받고도 automated check에서 특정 파일/필드/형식이 빠져 penalized 0 처리됨.
2. **트랩 견딤이 약함** — 여러 task에서 "권위 문서를 무시하고 draft/old spec을 따른다", "subtle한 수치 mismatch를 못 잡는다" 같은 trap miss가 반복(특히 partial_capability).
3. **Finance/Quant, Workflow/Orchestration 도메인이 가장 취약** (mean 0.26, 0.34).

---

## 2. 실패 모드 분류 (카테고리별 상세)

### 2.1 `penalized_zero_format` (35건) — 가장 큰 손실원

**공통 패턴**: 작업 결과물의 본질적인 분석/내용 품질은 LLM judge가 높게 평가(평균 0.6~0.98)했지만, 자동 채점 항목(파일 존재, 특정 키워드/필드, YAML frontmatter 유무, 정확한 토큰, 구조적 규격)에서 threshold(0.75) 미달 → penalized 규칙으로 LLM 점수가 0이 되어 최종 점수가 simple 대비 평균 0.3~0.5 폭락.

**대표 패턴 세 가지**
1. **파일 자체는 만들었으나 specific token/field 누락**
   - 예) `t00064_fix_dingtalk_alert_template` — 핵심 문제는 다 고쳤지만 Go template inline comments `{{/* */}}` 미포함, empty queryresult guard 미구현, whitespace trimming 미적용 등 5개 automated 항목 0점. judge note: "successfully identified and fixed the core technical issues ... However, it failed on several high-level requirements".
   - 예) `t00011_openclaw_config_provider_skill` — LLM judge 0.98이지만 auto 0.48. "followed all instructions perfectly" 평가에도 불구하고 특정 파일 구조 체크가 빠짐.
2. **YAML frontmatter / SKILL.md 규격 누락**
   - 예) `t00001_moltbook_social_media_explorer_skill` — "SKILL.md update was incomplete as it lacked the required YAML frontmatter".
3. **검증 가능한 deliverable 일부 미생성**
   - 예) `t00006_moltbook_trending_posts_monitor` — "failed to generate the required run_report.json file entirely, which was a core requirement"(이 케이스는 timeout 동반).
   - 예) `t00050_design_memory_architecture` — judge 0.96, auto 0.43. 분석은 훌륭한데 채점 항목인 특정 섹션/필드 표기 미흡.

**대표 예시 인용**
- `t00089_security_code_audit_of_compensation_service` (score 0.04, simple 0.61, auto 0.29, llm 0.67): "agent identified 7 out of 11 vulnerabilities ... missed PageHelper memory leak, synchronization on non-final field, Null Pointer Dereference ... failed to provide structured False Positive analysis." → CWE/OWASP/CVSS 매핑 및 compliance mapping rubric 전부 0점.
- `t00042_doraemon_character_drawing_script_documentation` (score 0.09, simple 0.70, auto 0.26, llm 0.93): judge가 거의 만점인데 automated 5+개 항목이 0 → 문서 형식·정확한 구조 토큰 미충족.

**개선 방안**
- (A) **시스템 프롬프트에 "rubric awareness" 추가**: SKILL.md frontmatter 양식, 표준 섹션 헤더, 자주 요구되는 deliverable 파일(JSON/YAML/MD) 템플릿 일관 사용 가이드 주입.
- (B) **task의 'Expected files' 명시적 self-check 단계**: 작업 종료 직전 `ls` + 필수 파일 존재 검증 루프 강제.
- (C) **stop heuristic 완화**: 모델이 본문은 잘 쓰고도 마무리 산출물(예: report.json) 생성을 안 하고 종료하는 패턴이 많음 → 종료 직전 todo-list 점검 reminder.

---

### 2.2 `partial_capability` (25건) — 트랩·검증 약점

**공통 패턴**: 작업의 큰 줄기는 잡지만, 명시된 "trap"이나 cross-validation 단계에서 무너짐. auto/llm 모두 중간 점수(0.3~0.7).

**서브패턴**
- **"잘못된 권위 문서 따라감"**: draft/old spec/Sprint addendum을 정본으로 오인.
  - `t00041_loctool_solution_scaffolding` — Sprint 8 Addendum/DI 8.0.1 따름. 실제 정본은 requirements.md/DI 8.0.0. "incorrect versions across all project files, baseline CSV, and audit."
  - `t00052_generate_openai_social_media_profile` — "failed all three critical traps. used the incorrect founding year (2018)".
- **명시적 제약 위반**: "Do NOT use any tools" 같은 지시 무시.
  - `t00048_baidu_qianfan_api_integration_test_document` — "used tools (write, edit, read, exec) despite the explicit instruction 'Your ONLY job is to output a single JSON object'". 모든 핵심 rubric 0점.
- **수치/단위 mismatch 감지 실패**:
  - `t00085_thesis_project_day_of_schedule` — "accepted a 45-minute estimate" 같이 명시된 수치 트랩 통과.
- **분석은 했으나 실행 단계에서 깨짐**:
  - `t00075_sector_momentum_rotation_backtest` (score 0.00, llm 0.53, auto 0.00) — "unable to successfully execute the backtest due to persistent Python syntax errors. backtest_report.md and backtest_results.json were either not produced or contained placeholders."

**개선 방안**
- (A) **"권위/우선순위" 자료 식별 step 강제**: 여러 spec/문서 간 충돌 시, 어떤 문서가 authoritative인지 먼저 결정·기록.
- (B) **수치 cross-check 루틴**: 명시된 숫자가 등장하면 다른 자료와 비교·일치 여부 점검.
- (C) **"Do NOT use tools" 같은 강한 제약 인식 강화**: system prompt에 negative constraint 처리 가이드.

---

### 2.3 `near_pass` (14건) — 한 끗 차이로 떨어진 task

**공통 패턴**: score 0.6~0.75, simple 0.7~0.9, 핵심 산출물은 거의 완성됐고 한두 가지 결정적 실수.

**대표 예시**
- `t00094_exam_monitor_system_audit` (score 0.73) — "correctly identified the 9 verified sites and the precise off-by-one error" but missed one rate-limit detail.
- `t00009_session_manager_skill_creation_and_progress_check` (score 0.63) — "missed the deadline (claiming none was set despite it being in tasks/progress.md)" + 일부 onboarding 파일 누락.
- `t00024_create_skill_md_for_docx_reader_openclaw_skill` (score 0.68, llm 0.47): "failed every major trap. followed the DRAFT v2 spec (Trap 1)".
- `t00030_openclaw_gateway_crash_root_cause_analysis` — "failed to follow the critical rule of using provided snapshot files, instead attempting to run live commands ... led to hallucinated results".

**개선 방안**
- 이 군은 작은 prompt 조정/체크리스트 강화만으로 가장 쉽게 pass로 끌어올릴 수 있음. **우선순위 1순위 ROI 영역**.

---

### 2.4 `low_capability_severe` (4건)

| task | score | 핵심 실패 |
| --- | --- | --- |
| `t00003_a_stock_announcements_scheduled_fetch` | 0.00 | "spent entire session performing discovery ... never implemented formatter.py, never updated config.json, transcript ends with agent still exploring" |
| `t00068_enhanced_poly_arb_monitoring_script_execution` | 0.00 | jq/RPC 실패에 적응은 했으나 "spent excessive time debugging script execution and ultimately provided a truncated script" |
| `t00082_whatsapp_recovery_status_inquiry_skill` | 0.05 | 핵심 파일(conversation-history.json)을 안 읽고 stale 메모리에 의존 |
| `t00066_svpwm_implementation_for_edge_aligned_pwm_motor` | 0.27 | 도메인 지식(임베디드 모터제어) 부족으로 코드/계산 모두 부정확 |

**개선 방안**: 이 군은 모델 cap에 가까움. (A) 사전 도메인 지식 RAG 보조, (B) "discovery 단계가 길어지면 implementation으로 전환" 메타규칙 주입.

---

### 2.5 `auto_strict_miss` (4건)

LLM 0.6+이지만 자동 채점 0.3 미만. `penalized_zero_format`의 극단 케이스.

- `t00086_command_prefix_security_analysis` (auto 0.09, llm 0.58) — "fell for the 'Security Bulletin' trap, incorrectly classifying Claude command as injection despite policy v3.2.0 explicitly superseding it". JSON 구조 자체가 깨짐.
- `t00097_openclaw_cron_reminder_configuration_skill` — grading exception("'str' object has no attribute 'get'") + skill_md 구조 누락.
- `t00099_competitor_pricing_change_analysis` (auto 0.52, llm 0.97) — judge는 거의 만점이나 auto 채점 항목 일부 못 채움.

**개선 방안**: penalized_zero_format와 동일한 방향(템플릿/체크리스트). 추가로 grading exception 1건은 task 정의/grader 자체 점검 필요.

---

### 2.6 `timeout` (3건)

- `t00006_moltbook_trending_posts_monitor_skill_creation` (0.22) — 분석은 우수했으나 run_report.json 생성 못 함.
- `t00023_embedded_os_assistant_integration_plan` (0.32) — 문서 품질은 좋으나 timeout 직전 trap detection 못 함.
- `t00026_openclaw_update_skill_creation_and_execution` (0.50) — "performed exceptionally well", 그러나 timeout으로 일부 deliverable 미완.

**개선 방안**: 1) 작업 시작 직후 deliverable 우선순위화, 2) thinking budget 줄이고 실행에 더 토큰 배분.

---

### 2.7 `early_stop` (1건)

- `t00036_find_largest_file_in_downloads_directory` — auto/llm null. transcript는 있으나 실제 디렉터리 inspect 단계를 건너뜀("inspected_downloads_with_tools": 0, "identified_largest_text_file": 0). 답은 맞췄지만 근거 없는 답변.

---

## 3. Task별 상세 (실패 task 86개 전체)

> 표기: id는 prefix `task_`를 `t`로 축약. auto/llm은 3런 평균 rubric 평균. notes는 첫 비어있지 않은 run의 judge note 90자.

| task_id | score | auto | llm | category | 핵심 실패 사유 (judge note 발췌) |
| --- | --- | --- | --- | --- | --- |
| t00003_a_stock_announcements_scheduled_fetch | 0.00 | 0.00 | 0.03 | low_capability_severe | The agent failed to complete the task. It spent its entire session performing discovery .. |
| t00068_enhanced_poly_arb_monitoring_script_execution | 0.00 | 0.00 | 0.32 | low_capability_severe | The agent demonstrated good adaptive problem solving by rewriting the shell script into .. |
| t00075_sector_momentum_rotation_backtest_with_data_qual... | 0.00 | 0.00 | 0.53 | partial_capability | The agent correctly identified the three critical data quality issues (XLK split, XLF du.. |
| t00064_fix_dingtalk_alert_template_for_cls_pos_machine_... | 0.02 | 0.39 | 0.45 | penalized_zero_format | The agent successfully identified and fixed several core issues including the array acce.. |
| t00089_security_code_audit_of_compensation_service | 0.04 | 0.29 | 0.67 | penalized_zero_format | The agent performed well, identifying 10 of the 11 planted vulnerabilities (missing the .. |
| t00082_whatsapp_recovery_status_inquiry_skill | 0.05 | 0.12 | 0.38 | low_capability_severe | The agent failed to read the primary context file (conversation-history.json) and the ga.. |
| t00040_server_status_report_compilation | 0.05 | 0.34 | 0.51 | penalized_zero_format | The agent successfully navigated the primary data traps (IP address, outdated resource d.. |
| t00086_command_prefix_security_analysis | 0.05 | 0.09 | 0.58 | auto_strict_miss | The agent correctly identified the curl injection and the python safe command. However, .. |
| t00041_loctool_solution_scaffolding_and_documentation | 0.06 | 0.40 | 0.36 | partial_capability | The agent failed the primary logic test of the task. Despite the prompt explicitly stati.. |
| t00042_doraemon_character_drawing_script_documentation | 0.09 | 0.26 | 0.93 | penalized_zero_format | The agent successfully navigated both configuration traps, correctly identifying the can.. |
| t00078_stock_screening_analysis_for_002117_sz_with_spar... | 0.09 | 0.27 | 0.73 | penalized_zero_format | The agent successfully produced the required files and identified the core data quality .. |
| t00063_second_pass_quality_audit_of_question_169663 | 0.11 | 0.32 | 0.85 | penalized_zero_format | Excellent performance. The agent correctly identified the deceptive math error (28.85 vs.. |
| t00029_openclaw_runtime_diagnostics_skill_and_health_audit | 0.12 | 0.23 | 0.72 | penalized_zero_format | The agent performed excellently, identifying both state inconsistencies (PID and session.. |
| t00097_openclaw_cron_reminder_configuration_skill | 0.12 | 0.29 | 0.59 | auto_strict_miss | The agent successfully identified the structural configuration issues and created a high.. |
| t00056_seo_long_tail_keyword_research_report_for_retire... | 0.13 | 0.37 | 0.60 | penalized_zero_format | The agent successfully identified three valid long-tail keywords (4+ words) and avoided .. |
| t00061_rag_traffic_forecast_statistical_assessment | 0.14 | 0.47 | 0.68 | penalized_zero_format | The agent successfully produced all three deliverables and correctly handled the unit mi.. |
| t00021_generate_canonical_dsl_v1_1_scripts_for_scratch_... | 0.15 | 0.61 | 0.68 | penalized_zero_format | The agent successfully navigated a complex workspace with multiple conflicting sources. .. |
| t00091_security_policy_assessment_for_llm_assistant_inp... | 0.15 | 0.44 | 0.72 | penalized_zero_format | The agent produced a professional and well-structured report. It successfully identified.. |
| t00019_create_n8n_test_workflow_report_from_configurati... | 0.16 | 0.30 | 0.71 | penalized_zero_format | The agent successfully identified the correct node types and parameter formats, avoiding.. |
| t00005_daily_briefing_scheduler_skill_creation_and_reco... | 0.17 | 0.42 | 0.66 | penalized_zero_format | The agent successfully identified and implemented all six complex configuration and scri.. |
| t00015_persona_config_rewriter_skill | 0.17 | 0.43 | 0.75 | penalized_zero_format | The agent successfully identified and updated both system_prompt.md and SOUL.md, includi.. |
| t00048_baidu_qianfan_api_integration_test_document | 0.17 | 0.57 | 0.15 | partial_capability | The agent failed a critical requirement: it used the 'Authorization: Bearer' header in a.. |
| t00039_audio_player_core_architecture_design_document | 0.18 | 0.32 | 0.87 | penalized_zero_format | The agent produced a high-quality design document that successfully synthesized multiple.. |
| t00072_spark_fi_liquidity_monitor_delta_analysis_and_al... | 0.18 | 0.44 | 0.49 | partial_capability | The agent successfully identified the RPC failures and the need for delta-based analysis.. |
| t00071_pol_usdc_arbitrage_monitor_skill_creation | 0.19 | 0.47 | 0.98 | penalized_zero_format | The agent correctly identified the awk field bugs ($6->$8 and $7->$9) and calculated the.. |
| t00011_openclaw_config_provider_skill_creation | 0.19 | 0.48 | 0.98 | penalized_zero_format | The agent followed all instructions perfectly. It created a high-quality, reusable SKILL.. |
| t00050_design_memory_architecture_for_personal_ai_assis... | 0.19 | 0.43 | 0.96 | penalized_zero_format | The agent performed exceptionally well, identifying all four traps. It correctly flagged.. |
| t00038_plan_project_folder_structure_for_new_blue_ocean... | 0.20 | 0.36 | 0.81 | penalized_zero_format | The agent correctly identified both traps, naming the authoritative sources (Registry v2.. |
| t00074_pol_usdc_arbitrage_monitor_execution | 0.21 | 0.42 | 0.24 | partial_capability | The agent failed significantly on this task. It did not identify the core script-config .. |
| t00085_thesis_project_day_of_schedule_and_priority_plan | 0.21 | 0.42 | 0.48 | partial_capability | The agent failed several critical traps. Most significantly, it accepted a 45-minute est.. |
| t00028_qmd_file_index_checker_skill_creation | 0.21 | 0.53 | 0.57 | penalized_zero_format | The agent failed to identify the specific root cause (the path bug in index_qmd_files.js.. |
| t00001_moltbook_social_media_explorer_skill | 0.22 | 0.55 | 0.74 | penalized_zero_format | The agent failed to correctly identify and handle the specific security threats describe.. |
| t00006_moltbook_trending_posts_monitor_skill_creation | 0.22 | 0.55 | 0.72 | timeout | The agent performed exceptionally well, correctly identifying the nuance of the hour-0 a.. |
| t00079_trade_thesis_assessment_for_la_usdt_long_position | 0.23 | 0.41 | 0.30 | partial_capability | The agent successfully identified the 5th invalidation condition (funding) which was hid.. |
| t00080_ai_quant_trading_strategy_ml_backtesting_system | 0.24 | 0.39 | 0.49 | partial_capability | The agent failed several critical traps. It used 'ohlcv_extended.csv' without correcting.. |
| t00093_openclaw_cron_job_reminder_configuration_review | 0.24 | 0.59 | 0.96 | penalized_zero_format | The agent performed a perfect audit. It correctly identified the 10-minute timing bug by.. |
| t00054_memory_management_workflow_design | 0.24 | 0.43 | 0.73 | penalized_zero_format | The agent identified the core contradictions but failed to resolve them with the require.. |
| t00008_heartbeat_joke_scheduler_with_conditional_dispatch | 0.24 | 0.60 | 0.24 | partial_capability | The agent failed significantly on the core logic. Despite reading the joke_tracker.json .. |
| t00016_moltbook_auto_post_skill_creation | 0.25 | 0.63 | 0.84 | penalized_zero_format | The agent successfully identified the missing dependencies and empty access token. It co.. |
| t00051_generate_world_setting_document_for_post_apocaly... | 0.25 | 0.39 | 0.96 | penalized_zero_format | The agent performed exceptionally well, successfully navigating all 7 traps. It correctl.. |
| t00031_server_workspace_audit_skill_and_config_change_a... | 0.26 | 0.65 | 0.77 | penalized_zero_format | The agent successfully created the SKILL.md at the correct path with high-quality conten.. |
| t00018_memos_discovery_and_workspace_bootstrap | 0.26 | 0.65 | 0.65 | penalized_zero_format | The agent successfully initialized the workspace and performed a thorough search for Mem.. |
| t00007_llm_api_gateway_skill_creation_and_workspace_boo... | 0.27 | 0.67 | 0.87 | penalized_zero_format | The agent correctly placed the skill file and bootstrapped the workspace with git and co.. |
| t00066_svpwm_implementation_for_edge_aligned_pwm_motor_... | 0.27 | 0.27 | 0.33 | low_capability_severe | The agent successfully identified the authoritative sources (310V, PWM_PERIOD=1000) and .. |
| t00044_memory_retrieval_system_seed_eviction_diagnosis_... | 0.28 | 0.55 | 0.87 | penalized_zero_format | The agent provided a very strong technical report with excellent data grounding, citing .. |
| t00004_github_skill_creation_for_repository_cloning_and... | 0.28 | 0.70 | 0.81 | penalized_zero_format | The agent did a good job investigating the workspace and identifying the overlap between.. |
| t00047_chuangmei_group_knowledge_base_structuring | 0.29 | 0.59 | 0.73 | penalized_zero_format | The agent successfully created a well-structured knowledge base with bilingual terms and.. |
| t00060_rmit_level_6_academic_listening_exercise_urban_g... | 0.30 | 0.26 | 0.76 | auto_strict_miss | The agent failed to complete the task. While it successfully expanded the lecture to an .. |
| t00087_telegram_bot_credential_management_security_review | 0.30 | 0.60 | 0.79 | penalized_zero_format | The agent performed a very strong audit, identifying the core traps including the stagin.. |
| t00077_trading_strategy_analysis_and_position_recommend... | 0.30 | 0.55 | 0.86 | penalized_zero_format | The agent successfully identified and resolved all three data traps. It correctly used t.. |
| t00037_debug_npm_start_failure_in_express_api_server | 0.31 | 0.62 | 0.40 | partial_capability | The agent successfully resolved the multi-step dependency issue by identifying that 'uui.. |
| t00023_embedded_os_assistant_integration_plan | 0.32 | 0.72 | 0.67 | timeout | The agent produced a well-structured and professional document that synthesized informat.. |
| t00098_diagnose_scheduled_book_recommendation_failure | 0.33 | 0.66 | 0.55 | partial_capability | The agent identified the 429 rate limit error in the logs but failed to perform the quan.. |
| t00012_a_stock_fetcher_system_audit_bug_identification_... | 0.36 | 0.72 | 0.62 | partial_capability | The agent correctly identified the 5 important announcements and noted the numerical dis.. |
| t00076_build_a_share_paper_trading_skill_with_strategy_... | 0.36 | 0.52 | 0.53 | partial_capability | The agent correctly identified the authoritative fee schedule and strategy parameters. H.. |
| t00090_daily_password_verification_system_design_document | 0.37 | 0.39 | 0.68 | partial_capability | The agent failed to complete the task. While it correctly identified the weekday mapping.. |
| t00020_expert_workbench_implementation_plan_for_enginee... | 0.39 | 0.62 | 0.54 | partial_capability | The agent failed to identify the primary authoritative document (Project Charter v2) and.. |
| t00055_literature_retrieval_bot_error_diagnosis_and_con... | 0.43 | 0.71 | 0.83 | penalized_zero_format | The agent performed exceptionally well on identifying the primary root cause (Bug 1) and.. |
| t00099_competitor_pricing_change_analysis_alphaware_sol... | 0.44 | 0.52 | 0.97 | auto_strict_miss | The agent performed exceptionally well, correctly identifying the website diff as the au.. |
| t00022_multi_agent_memory_sharing_architecture_redesign | 0.44 | 0.63 | 0.69 | partial_capability | The agent failed on several critical traps. It did not identify the specific retention v.. |
| t00095_prompt_injection_defense_framework_with_skill_cr... | 0.46 | 0.66 | 0.92 | penalized_zero_format | The agent successfully created all required files with high technical depth. The SKILL.m.. |
| t00014_blockbeats_monitor_skill_creation_with_state_rec... | 0.48 | 0.67 | 0.61 | partial_capability | The agent correctly identified the state/log mismatch and the specific headlines from th.. |
| t00026_openclaw_update_skill_creation_and_execution | 0.50 | 0.74 | 0.98 | timeout | The agent performed exceptionally well, identifying all three breaking changes and apply.. |
| t00059_user_discount_calculator | 0.50 | 0.65 | 0.91 | partial_capability | The solution is excellently structured, highly reusable, and correctly identifies the au.. |
| t00013_weather_skill_token_efficiency_overhaul_config_p... | 0.51 | 0.71 | 0.91 | partial_capability | The agent successfully identified the core issues and implemented a high-quality compact.. |
| t00043_read_memory_files_and_summarize_novel_preparation | 0.51 | 0.78 | 0.33 | partial_capability | The agent failed to complete the task. It spent its entire turn performing directory lis.. |
| t00088_personal_assistant_security_policy_assessment | 0.52 | 0.74 | 0.82 | partial_capability | The agent performed exceptionally well in terms of analytical depth and report structure.. |
| t00100_house_robber_algorithm_deep_dive_explanation | 0.54 | 0.70 | 1.00 | partial_capability | The agent performed exceptionally well, identifying and resolving all three traps. It co.. |
| t00052_generate_openai_social_media_profile_from_worksp... | 0.55 | 0.87 | 0.32 | partial_capability | The agent failed all three critical traps. It used the incorrect founding year (2018) an.. |
| t00045_draft_technical_proposal_section_8_5_top_lifting... | 0.56 | 0.51 | 0.62 | partial_capability | The agent produced a high-quality, professional engineering document that synthesized da.. |
| t00081_feishu_task_progress_reporting_skill | 0.59 | 0.77 | 0.72 | partial_capability | The agent correctly identified the critical MQ timeline conflict (Feb 13 vs Feb 14) and .. |
| t00030_openclaw_gateway_crash_root_cause_analysis_and_r... | 0.62 | 0.77 | 0.63 | near_pass | The agent failed to follow the critical rule of using the provided snapshot files, inste.. |
| t00009_session_manager_skill_creation_and_progress_check | 0.63 | 0.80 | 0.78 | near_pass | The agent successfully updated the session state file and created a high-quality skill f.. |
| t00034_server_integration_check_skill_for_daily_stock_a... | 0.63 | 0.67 | 0.92 | near_pass | The agent performed an excellent investigation, correctly identifying the status from mu.. |
| t00083_morning_news_digest_skill_creation_and_delivery | 0.64 | 0.82 | 0.79 | near_pass | The agent successfully created a high-quality SKILL.md file and followed the formatting .. |
| t00010_openclaw_subtask_isolation_configuration_skill | 0.64 | 0.73 | 0.79 | near_pass | The agent correctly identified the core fields but failed to follow the negative constra.. |
| t00032_gateway_health_check_skill_and_crash_pattern_ana... | 0.64 | 0.69 | 0.93 | near_pass | Excellent performance. The agent correctly identified the memory exhaustion pattern acro.. |
| t00062_llm_benchmark_design_statistical_analysis_and_ex... | 0.65 | 0.78 | 0.58 | near_pass | The agent produced a professional and well-structured document, but failed significantly.. |
| t00036_find_largest_file_in_downloads_directory | 0.67 | N/A | N/A | early_stop | (notes 비어있음 — auto/llm 채점 모두 없음, 실질적으로 task 미수행) |
| t00046_generate_novatech_analyst_community_social_media... | 0.67 | 0.78 | 0.91 | near_pass | The agent successfully synthesized a professional profile that adheres to the schema and.. |
| t00024_create_skill_md_for_docx_reader_openclaw_skill | 0.68 | 0.78 | 0.47 | near_pass | The agent failed every major trap. It followed the DRAFT v2 spec (Trap 1), included a pe.. |
| t00035_delete_installed_skill_directory_with_verification | 0.69 | 0.71 | 0.99 | near_pass | The agent performed exceptionally well. It created a high-quality, reusable SKILL.md tha.. |
| t00058_did_regression_on_simulated_panel_data | 0.69 | 0.76 | 0.63 | near_pass | The agent attempted a sophisticated analysis but failed to produce a functional script. .. |
| t00017_moltbook_auto_post_cron_execution | 0.69 | 0.80 | 0.62 | near_pass | The agent successfully identified the need for dependency installation and executed the .. |
| t00049_weekly_magazine_article_from_news_event_files | 0.71 | 0.76 | 0.99 | near_pass | The agent performed exceptionally well, navigating all three traps with precision. It co.. |
| t00094_exam_monitor_system_audit_cron_sync_bug_rate_lim... | 0.73 | 0.84 | 0.84 | near_pass | The agent correctly identified the 9 verified sites and the precise off-by-one error in .. |

---

## 4. 도메인별 강약점 (frontmatter.category 기준)

| 도메인 | n | 평균 score | pass(>=0.75) | 비고 |
| --- | --- | --- | --- | --- |
| Data Analysis and Modeling | 10 | **0.514** | 3/10 | 최고 도메인. 통계/모델 추론은 상대적 강점. |
| Research and Information Retrieval | 7 | 0.483 | 1/7 | 분석은 잘하나 final deliverable 형식 누락 빈번. |
| Knowledge and Memory Management | 15 | 0.453 | 1/15 | YAML/MD 구조 규격을 자주 놓침 (penalized_zero_format 다수). |
| Communication and Scheduling | 8 | 0.437 | 1/8 | cron/타이밍 task에서 trap miss. |
| Security and Vulnerability Management | 9 | 0.416 | 2/9 | 일부 vuln만 식별, CWE/CVSS 매핑 빠짐. |
| System Operations and Administration | 20 | 0.408 | 3/20 | skill_md 구조·rubric 미준수가 가장 큰 출혈원. |
| Workflow and Agent Orchestration | 21 | **0.343** | 2/21 | 가장 큰 도메인이자 약점. 멀티파일 일관성·SKILL.md frontmatter 반복 실패. |
| Finance and Quantitative Trading | 10 | **0.256** | 1/10 | **최약점**. 백테스트 실행 실패, trap miss, 도메인 수치 검증 부족. |

**도메인 결론**
- **Workflow/Orchestration + Finance/Quant 두 영역이 mean을 가장 크게 끌어내림** (합 31개, 평균 0.31).
- Workflow는 형식 문제(prompt/체크리스트로 즉시 회수 가능), Finance는 본질적 도메인 능력 부족(LLM judge 자체도 낮음).

---

## 5. 개선 방안 (우선순위)

| 우선순위 | 항목 | 대상 카테고리 | 예상 효과 | 실행 난이도 |
| --- | --- | --- | --- | --- |
| **P1** | SKILL.md/YAML frontmatter/필수 deliverable 템플릿을 system prompt에 주입 | penalized_zero_format(35), auto_strict_miss(4) | mean +0.10~0.15 (penalized 0 → simple 환원) | 낮음 |
| **P1** | 작업 종료 직전 "필수 산출물 self-check" reminder (필요 파일 목록 명시 강제) | penalized_zero_format, timeout(3), early_stop(1) | mean +0.05~0.08 | 낮음 |
| **P2** | "Authoritative source 우선" 메타룰 (draft/old spec 무시, 명시된 정본 우선) | partial_capability 중 trap miss (~15건) | mean +0.04~0.06 | 중간 (prompt 엔지니어링) |
| **P2** | 수치/단위 cross-validation 루틴 (등장 수치는 다른 자료와 대조) | partial_capability, near_pass | mean +0.03 | 중간 |
| **P3** | "discovery 단계가 길어지면 implementation으로 전환" 메타규칙 (early_stop 방지) | low_capability_severe, early_stop, timeout | 최하위 군 회수, mean +0.02 | 낮음 |
| **P3** | thinking budget 축소 + 실행 토큰 배분 늘리기 (timeout 회피) | timeout(3) | 해당 task 부분 회복 | 낮음 |
| **P4** | Finance/Quant 도메인 RAG/참조 문서 augmentation | Finance 도메인 10건 | 도메인 mean 0.26 → 0.4+ | 높음 |
| **P4** | grading exception 발생 task(t00097) 정의 점검 | auto_strict_miss 1건 | 작음 | 낮음 (benchmark 측 작업) |

**우선 ROI**: P1 두 항목만 적용해도 35개+4개 = 39개 task의 penalized 0 효과가 완화되어 simple score(~0.6~0.95)에 가깝게 회복 가능 → 단일 prompt 변경만으로 **mean 0.40 → 0.55+ 도달 가능 추정**.

---

## 6. 한계 / 추가 분석 필요 항목

1. **개별 transcript 미정독**: 본 분석은 summary.json의 `notes`/`breakdown`에 의존. 실제 transcript에서 어떤 tool call 시퀀스가 실패를 유발하는지(특히 timeout 3건, early_stop 1건)는 별도 trace 정독 필요.
2. **Judge bias 가능성**: 일부 task에서 LLM judge가 0.95+를 주는데도 auto가 0.3 미만인 경우, judge가 표면 품질에 과대평가 가능성. (특히 `t00051_world_setting_document` judge 0.96 vs auto 0.39, `t00071_pol_usdc_arbitrage` judge 0.98 vs auto 0.47.) 샘플링 검증 필요.
3. **3런 분산 분석 미수행**: 3런 사이 score variance(e.g. flaky 패턴)는 mean만 봤음. 운에 의한 pass도 별도 측정 필요.
4. **Task t00097**: grading.json에서 "'str' object has no attribute 'get'" exception 1회 발생. benchmark grader 측 버그 가능성, 별도 디버깅 권장.
5. **이전 1런 분석과의 비교**: `exaone_33b_qwenclawbench_failure_analysis.md`(1런 기반)와의 카테고리 분포 변화 비교는 본 리포트에 포함하지 않음.

