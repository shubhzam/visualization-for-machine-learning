# Open-model run, 2026-12-14: settings and checks

Two open-weight models through the same pipeline as `results/api_comparison_2026-12-07`
(`scripts/api_chat.py`, same 70-query sample, same prompts, batching and scoring).
Every number below comes from the saved `responses/*/call_*.json` files, `header_fixes.tsv` and the run logs.

## Models

| | Qwen2.5-Coder-32B-Instruct | Llama-3.3-70B-Instruct |
|---|---|---|
| Provider (api_chat.py) | `openrouter_qwen` | `openrouter_llama` |
| Model id | `qwen/qwen-2.5-coder-32b-instruct` | `meta-llama/llama-3.3-70b-instruct` |
| Endpoint | https://openrouter.ai/api/v1/chat/completions | same |
| OpenRouter provider pin | Cloudflare, `allow_fallbacks: false` | DeepInfra, `allow_fallbacks: false` |
| `--extra` | `{"provider":{"order":["cloudflare"],"allow_fallbacks":false}}` | `{"provider":{"order":["deepinfra"],"allow_fallbacks":false}}` |
| Why this provider | the only provider OpenRouter lists for this model | full 131k context, 16,384 max output, cheapest of 7 |
| Quantization | unknown (not published by OpenRouter for this endpoint) | fp8 (OpenRouter tag `deepinfra/turbo`) |
| Context / max output (OpenRouter listing) | 32,768 / 29,491 | 131,072 / 16,384 |
| Listed price per 1M tokens (in / out) | $0.66 / $1.00 | $0.10 / $0.32 |
| temperature | 0 | 0 |
| max_tokens | 16000 | 16000 |
| Reasoning setting | none | none |
| Provider that answered (all calls) | Cloudflare, 54 of 54 | DeepInfra, 46 of 46 |
| Model the response reports (all calls) | `qwen/qwen-2.5-coder-32b-instruct` | `meta-llama/llama-3.3-70b-instruct` |

Batch sizes: 10 queries per call for S1, S3 and the S4 self-repair rounds, and 5 for S2 (each query carries 3 worked examples).
S3 makes two calls per batch, a plan call (`call_NN_plan.json`) and a code call. S4 repairs at most 2 rounds.

## Calls, tokens and cost

Cost is the `usage.cost` OpenRouter returned with each call. The 10-query smoke tests ran with the same pinned settings,
so their answers are part of this run and their calls are counted here.

| Model | Strategy | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|---|
| Qwen2.5-Coder-32B | S1 | 7 | 29,835 | 12,096 | $0.0318 |
| | S2 | 22 | 193,473 | 12,717 | $0.1404 |
| | S3 (7 plan + 7 code) | 14 | 63,730 | 15,390 | $0.0575 |
| | S4 round 1 | 10 | 56,864 | 1,543 | $0.0391 |
| | S4 round 2 | 1 | 3,672 | 44 | $0.0025 |
| | **total** | **54** | **347,574** | **41,790** | **$0.271** |
| Llama-3.3-70B | S1 | 7 | 25,467 | 12,126 | $0.0064 |
| | S2 | 15 | 118,585 | 9,754 | $0.0150 |
| | S3 (8 plan + 8 code) | 16 | 57,588 | 17,827 | $0.0115 |
| | S4 round 1 | 7 | 37,865 | 1,193 | $0.0042 |
| | S4 round 2 | 1 | 2,983 | 467 | $0.0004 |
| | **total** | **46** | **242,488** | **41,367** | **$0.038** |

Not part of this run but paid: a first, unpinned Qwen smoke test (4 calls, about $0.009, stopped on the header problem
below) and a Llama-3.1-8B smoke test (9 calls, about $0.0015, dropped because it could not follow the batch format).
Both are kept outside the repo in the backup, not here.

## Re-asks

A query missing from a reply goes back into the queue and is asked again in a later batch. No reply was rejected outright
(no `rejected_*.txt`), and no call hit the output limit.

- Qwen, 18 calls answered only part of their batch. In each one it answered one query (in S2 usually the last) and skipped the rest:
  S2 batches 03, 05, 08, 13, 14, 16 (4 of 5), 07, 10 (3 of 5), 21 (3 of 4), 06, 09, 11, 12, 19, 20 (1 of 5);
  S4 round 1 batches 02, 04, 08 (1 of 10).
- Llama, 2 calls answered part of their batch: S2 batch 14 (4 of 5) and S3 batch 06 (9 of 10).
- Llama network events: 5 HTTP 429 responses, all absorbed by the script's own retries, and one connection reset in
  S3 batch 06. After the reset the same command was re-run, and it reused the S3 plan already saved in `call_06_plan.json`.

## Header fix (`fix_query_space` in scripts/api_chat.py)

Qwen sometimes writes `### QUERY988@x_name@DESC:0` with no space after QUERY, which `web_chat.parse_reply` does not match.
At temperature 0 every re-ask returns the same reply, so without the fix the run stops. The fix adds the space only when the
id is exactly one of the ids asked in that call. Otherwise the reply stays unparsed, as before. It runs before
`restore_ids`, and the raw `call_*.json` files are never changed. Every fix is in `header_fixes.tsv`
(time, model, strategy, batch, query id).

| Model | S1 | S2 | S3 | S4 round 1 | S4 round 2 | Total |
|---|---|---|---|---|---|---|
| Qwen2.5-Coder-32B | 5 | 5 | 5 | 38 | 3 | 56 |
| Llama-3.3-70B | 0 | 0 | 0 | 0 | 0 | 0 |

Checked before use: applied to all 115 replies of the 2026-12-07 run, the fix changes none of them. Re-scoring that run gave
all 840 outcomes identical to its committed results.csv.

## Sanity checks

| Check | Result | Numbers |
|---|---|---|
| Counts | PASS | 560 rows = 2 models x 4 strategies x 70; each of the 8 cells has 70 rows and all 70 query ids |
| Same query set as 2026-12-07 | PASS | 70 ids, identical set |
| Provider errors / empty calls | PASS | 0 provider_error outcomes; 0 empty replies in 100 calls |
| Truncation | PASS | 0 replies with finish_reason length/max_tokens (all 100 are `stop`); 0 rows flagged truncated |
| Settings actually sent | PASS | all 100 request bodies: model id as above, temperature 0, max_tokens 16000, the provider pin above, and no other keys besides messages; response model and provider match on every call |
| Batch integrity | FLAGGED (model behaviour, not a pipeline fault) | 35 flagged lines (Llama 25, Qwen 10): 33 are real mix-ups, and the other 2 (Qwen 1611:2 and 62:0) are correct answers whose code was copied onto another query; 0 legitimate duplicates (see below) |
| Leaks (CSV not given) | FLAGGED (model behaviour) | 43 cases: 42 are S2 batch mix-ups (35 Llama, 7 Qwen) and 1 is Qwen S3 1746 reading job_history, which the question implies but VisEval does not give |
| Reproducibility | FAIL | a second `api_chat.py score` (outputs/api-20261214T150457Z-b27e19) changed 2 of 560 outcomes, both Qwen: S2 2550:1 pass -> illegal_data, S3 11@y_name@ASC:2 illegal_data -> pass. The code and SVGs are identical (only the SVG timestamp differs). Re-running the checker 8 times on the same SVG gave 2550:1 pass 2/8 and 11@y_name@ASC:2 pass 1/8. With PYTHONHASHSEED fixed, each seed is stable (3 of 3) but the verdict depends on the seed (both pass only with seed 3 of 0-5), so the VisEval checker in the container depends on hash order. Numbers page rows affected: Qwen S2 42 vs 41, S3 51 vs 52, and the pooled feature rates. The committed numbers are from the first score (outputs/api-20261214T144004Z-fdfee9). The 2026-12-07 run was not checked for seed-dependent verdicts, so the same limitation may apply there. |
| Numbers page arithmetic | PASS | pass rates 25.7-78.6%, all in 0-100; failure types 65+1+24+113+15 = 218 = 560 - 342 passes; S1->S4 fixed/broken match results.csv |
| 2026-12-07 run untouched | PASS | `git diff --stat results/api_comparison_2026-12-07` empty; its 372 raw files have the same checksums before and after |
| Secrets | PASS | no OpenRouter key prefix in results/, web/, scripts/, tests/; no Authorization header or key in any call_*.json |
| Size | PASS | largest folder charts/ 17 MB, total 24 MB, no file over 50 MB |

### Batch mix-ups in S2

S2 puts three worked examples (with their code) before each of the 5 queries in a call. Both models sometimes answer a
worked example instead of the query, and Llama then often shifts every later answer down one header. The code under a
query's header then reads another query's tables. In the sandbox that CSV is missing, so the run fails as `invalid`.
Opened in the raw replies:

- Llama-3.3-70B: all 35 of its leak cases are in S2. In 10 it answered a worked example, in 24 it answered another query
  of the same call, and in 1 (batch 06, 2299:0) it answered its own question but also loads STUDENT.csv, the table of
  neighbour 539:0. Example: S2 batch 02 answered 1632's worked example under 1632, then put 1632's answer under 1384,
  1384's under 988, 988's under 1317 and 1317's under 406, and never answered 406. The shift shows in batches 02, 03, 06,
  08, 09, 11, 12, 13 and 14. Batches 04 and 05 have only the worked-example answer.
- Qwen2.5-Coder-32B: 7 answers read a neighbour's or a worked example's table (1632, 4029, 540, 2634, 1214, 868, 1556).
  In S2 batch 17, 1574:3 received 1611:2's code and 1465:0 received 62:0's code. The questions differ, so both are real
  mix-ups (1611 and 62 themselves are correct).
- Effect: Llama S2 pass rate is 25.7% against 62.9% in S1, and Qwen's is 60.0% against 77.1%. S2 for these two models
  measures batch-format failures as much as the effect of worked examples.
