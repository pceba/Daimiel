# NBA Voice Agent — Reproducible Evaluation & Ablation Report

- **Generated (UTC):** `2026-12-25T23:48:21.429648+00:00`
- **Dataset Size:** `37` benchmark cases across 7 NBA categories
- **Variants Evaluated:** `4`
- **Judge Cost:** `$0.00` (100% deterministic metrics; zero LLM-as-a-judge)

## Executive Ablation Comparison

| Variant | Cases | Tool Acc | Entity Acc | Numeric Recall | Grounding Pass | Abstention F1 | Voice OK | P50 TTFA (ms) | P95 TTFA (ms) | P50 Total (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| llm_only_no_tools | 37 | 8.1% | 31.1% | 3.6% | 0.0% | 0.0% | 100.0% | 0.4 | 0.7 | 0.9 |
| tools_no_er_no_rag | 37 | 46.0% | 41.9% | 52.7% | 100.0% | 57.1% | 100.0% | 19.4 | 53.1 | 22.8 |
| tools_er_bm25_rag | 37 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 8.4 | 36.8 | 10.5 |
| full_pipeline_hybrid | 37 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 8.7 | 25.6 | 10.7 |

## Category Breakdown (`full_pipeline_hybrid`)

| Category | Cases | Tool Acc | Entity Acc | Numeric Recall | Grounding Pass | Abstention Acc | Voice OK | P50 TTFA (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| slate_recap | 5 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 25.6 |
| box_score | 6 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 14.4 |
| advanced_analytics | 7 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 11.5 |
| clutch_pbp | 5 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 7.4 |
| rag_injury_news | 5 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 3.4 |
| multi_turn_coref | 5 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 7.5 |
| abstention_trap | 4 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 1.9 |

## Failure Analysis (`full_pipeline_hybrid`)

All **37/37** cases achieved 1.0 across tool selection, entity resolution, numeric/substring recall, grounding verification, abstention correctness, and spoken-style compliance.
