# Numbers for results/api_comparison_2026-12-07

Written by scripts/summarize_run.py from dashboard.json and paired_evaluation.json in that folder.

## Run

- 3 models x 4 strategies x 70 queries = 840 outputs
- 70 charts; provider errors: 0

## Pass rate (95% chart-clustered bootstrap interval)

| Model | S1 | S2 | S3 | S4 |
|---|---|---|---|---|
| claude-haiku-5-5-api | 52/70 = 74.3% [64.3, 84.3] | 55/70 = 78.6% [68.6, 87.1] | 56/70 = 80.0% [70.0, 88.6] | 54/70 = 77.1% [67.1, 85.7] |
| gemini-3.8-flash-api | 56/70 = 80.0% [70.0, 88.6] | 57/70 = 81.4% [71.4, 90.0] | 57/70 = 81.4% [71.4, 90.0] | 56/70 = 80.0% [70.0, 88.6] |
| gpt-6-luna-api | 56/70 = 80.0% [70.0, 88.6] | 56/70 = 80.0% [70.0, 88.6] | 55/70 = 78.6% [68.6, 88.6] | 57/70 = 81.4% [72.9, 90.0] |

## First failing check, all 173 failures

- invalid: 5/173 (2.9%)
- unparseable: 1/173 (0.6%)
- illegal_chart: 19/173 (11.0%)
- illegal_data: 143/173 (82.7%)
- illegal_order: 5/173 (2.9%)

## S1 to S4 (self-repair)

- claude-haiku-5-5-api: fixed 2, broken 0, failure changed 1, net +2; S4 final code differs from S1 code on 7 of 70
- gemini-3.8-flash-api: fixed 0, broken 0, failure changed 0, net +0; S4 final code differs from S1 code on 0 of 70
- gpt-6-luna-api: fixed 2, broken 1, failure changed 0, net +1; S4 final code differs from S1 code on 6 of 70

## Paired tests (exact McNemar, Holm-corrected)

- Strategy vs strategy within a model (18 tests, from paired_evaluation.json; this script reproduces every p and adjusted p): smallest p = 0.289, significant after Holm: 0
- Model vs model within a strategy (12 tests, computed here): smallest p = 0.219, smallest Holm-adjusted p = 1.000, significant after Holm: 0

## Per query

- Pass in all 12 conditions: 41 of 70
- Fail in all 12 conditions: 5
    - 11@y_name@ASC:2 (Stacked Bar): {'illegal_chart': 11, 'illegal_order': 1}: Show all the ranks and the number of male and female faculty for each rank in a bar chart, rank by the Y in ascending.
    - 1349@x_name@ASC:0 (Grouping Line): {'illegal_data': 11, 'invalid': 1}: Draw a line chart about the change of the amount of Start_from over Start_from , and group by attribute Is_full_time and bin start_from by year, rank x axis in asc order.
    - 1741:0 (Scatter): {'illegal_data': 12}: For those employees who did not have any job in the past, show me about the correlation between  salary and  commission_pct  in a scatter chart.
    - 1746@x_name@ASC:1 (Line): {'illegal_data': 12}: For those employees who did not have any job in the past, return a line chart about the change of salary over hire_date , and I want to sort by the X-axis in ascending.
    - 942@x_name@DESC:0 (Grouping Line): {'illegal_data': 12}: How many accounts are opened in each year? Show a group line chart that group by other account details, and could you order by the x axis in asc?

## Pass rate by feature, pooled over all 12 conditions

- chart_type: Bar: 115/120 (95.8%); Grouping Line: 59/120 (49.2%); Grouping Scatter: 119/120 (99.2%); Line: 94/120 (78.3%); Pie: 96/120 (80.0%); Scatter: 91/120 (75.8%); Stacked Bar: 93/120 (77.5%)
- hardness: Easy: 256/276 (92.8%); Extra Hard: 65/120 (54.2%); Hard: 164/216 (75.9%); Medium: 182/228 (79.8%)
- join: False: 500/612 (81.7%); True: 167/228 (73.2%)
- multi_table: False: 493/600 (82.2%); True: 174/240 (72.5%)
- sort: False: 455/552 (82.4%); True: 212/288 (73.6%)
- binning: False: 631/744 (84.8%); True: 36/96 (37.5%)
- three_channels: False: 396/480 (82.5%); True: 271/360 (75.3%)

## Code that names a CSV it was not given

Names are compared ignoring case. "Run failed" means the sandbox stopped because that file was missing.

- claude-haiku-5-5-api S2 1632@y_name@ASC:2 (invalid): names appointment, physician; given departments, employees; run failed on physician
- claude-haiku-5-5-api S2 942@x_name@DESC:0 (illegal_data): names account; given accounts; run did not fail on it
- gemini-3.8-flash-api S1 1746@x_name@ASC:1 (illegal_data): names job_history; given employees; run did not fail on it
- gemini-3.8-flash-api S1 1741:0 (illegal_data): names job_history; given employees; run did not fail on it
- gemini-3.8-flash-api S2 1741:0 (illegal_data): names job_history; given employees; run did not fail on it
- gemini-3.8-flash-api S3 1746@x_name@ASC:1 (illegal_data): names job_history; given employees; run did not fail on it
- gemini-3.8-flash-api S3 1741:0 (illegal_data): names job_history; given employees; run did not fail on it
- gemini-3.8-flash-api S4 1746@x_name@ASC:1 (illegal_data): names job_history; given employees; run did not fail on it
- gemini-3.8-flash-api S4 1741:0 (illegal_data): names job_history; given employees; run did not fail on it
- gpt-6-luna-api S2 2781:0 (invalid): names hiring; given player, player_attributes; run failed on hiring
- gpt-6-luna-api S2 1349@x_name@ASC:0 (invalid): names game; given hiring; run failed on game
- gpt-6-luna-api S4 1741:0 (illegal_data): names job_history; given employees; run did not fail on it

## Answers in one call that read another query's table or repeat another answer

- gemini-3.8-flash S2 batch_08 1746@x_name@ASC:1: same code as 1869@x_name@ASC:0
- gemini-3.8-flash S2 batch_08 1869@x_name@ASC:0: same code as 1746@x_name@ASC:1
- gpt-6-luna S1 batch_04 1746@x_name@ASC:1: same code as 1869@x_name@ASC:0
- gpt-6-luna S1 batch_04 1869@x_name@ASC:0: same code as 1746@x_name@ASC:1
- gpt-6-luna S2 batch_03 2781:0: reads a table given to 1349@x_name@ASC:0
- gpt-6-luna S2 batch_03 1349@x_name@ASC:0: reads a table given to 1484@x_name@ASC:0; same code as 1484@x_name@ASC:0
- gpt-6-luna S2 batch_03 1484@x_name@ASC:0: same code as 1349@x_name@ASC:0
- gpt-6-luna S2 batch_08 1746@x_name@ASC:1: same code as 1869@x_name@ASC:0
- gpt-6-luna S2 batch_08 1869@x_name@ASC:0: same code as 1746@x_name@ASC:1

## SQL that reads a table VisEval does not give the model

- Whole benchmark: 14 charts, 31 of 2524 queries, 27 in the evaluation split
- In this run: 2 charts: 1741, 1746@x_name@ASC
