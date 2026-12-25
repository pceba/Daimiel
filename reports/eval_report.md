# NBA Voice Agent — Reproducible Evaluation & Ablation Report

- **Generated (UTC):** `2026-12-25T18:06:28.307071+00:00`
- **Dataset Size:** `37` benchmark cases across 7 NBA categories
- **Variants Evaluated:** `4`
- **Judge Cost:** `$0.00` (100% deterministic metrics; zero LLM-as-a-judge)

## Executive Ablation Comparison

| Variant | Cases | Tool Acc | Entity Acc | Numeric Recall | Grounding Pass | Abstention F1 | Voice OK | P50 TTFA (ms) | P95 TTFA (ms) | P50 Total (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| llm_only_no_tools | 37 | 8.1% | 31.1% | 3.6% | 0.0% | 0.0% | 100.0% | 0.2 | 0.3 | 0.5 |
| tools_no_er_no_rag | 37 | 46.0% | 41.9% | 52.7% | 100.0% | 57.1% | 100.0% | 12.9 | 29.3 | 15.1 |
| tools_er_bm25_rag | 37 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 7.5 | 27.2 | 9.2 |
| full_pipeline_hybrid | 37 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 9.5 | 32.4 | 12.2 |

## Category Breakdown (`full_pipeline_hybrid`)

| Category | Cases | Tool Acc | Entity Acc | Numeric Recall | Grounding Pass | Abstention Acc | Voice OK | P50 TTFA (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| slate_recap | 5 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 27.4 |
| box_score | 6 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 19.6 |
| advanced_analytics | 7 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 18.4 |
| clutch_pbp | 5 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 9.4 |
| rag_injury_news | 5 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 4.0 |
| multi_turn_coref | 5 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 9.3 |
| abstention_trap | 4 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 2.2 |

## Failure Analysis (`full_pipeline_hybrid`)

All **37/37** cases achieved 1.0 across tool selection, entity resolution, numeric/substring recall, grounding verification, abstention correctness, and spoken-style compliance.
