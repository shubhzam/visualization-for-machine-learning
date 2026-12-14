# Numbers for results/open_models_2026-12-14

Written by scripts/summarize_run.py from dashboard.json and paired_evaluation.json in that folder.

## Run

- 2 models x 4 strategies x 70 queries = 560 outputs
- 70 charts; provider errors: 0

## Pass rate (95% chart-clustered bootstrap interval)

| Model | S1 | S2 | S3 | S4 |
|---|---|---|---|---|
| meta-llama_llama-3.3-70b-instruct-api | 44/70 = 62.9% [51.4, 74.3] | 18/70 = 25.7% [15.7, 37.1] | 33/70 = 47.1% [35.7, 58.6] | 45/70 = 64.3% [52.9, 74.3] |
| qwen_qwen-2.5-coder-32b-instruct-api | 54/70 = 77.1% [67.1, 85.7] | 42/70 = 60.0% [48.6, 70.0] | 51/70 = 72.9% [62.9, 82.9] | 55/70 = 78.6% [70.0, 87.1] |

## First failing check, all 218 failures

- invalid: 65/218 (29.8%)
- unparseable: 1/218 (0.5%)
- illegal_chart: 24/218 (11.0%)
- illegal_data: 113/218 (51.8%)
- illegal_order: 15/218 (6.9%)

## S1 to S4 (self-repair)

- meta-llama_llama-3.3-70b-instruct-api: fixed 1, broken 0, failure changed 0, net +1; S4 final code differs from S1 code on 3 of 70
- qwen_qwen-2.5-coder-32b-instruct-api: fixed 1, broken 0, failure changed 1, net +1; S4 final code differs from S1 code on 3 of 70

## Paired tests (exact McNemar, Holm-corrected)

- Strategy vs strategy within a model (12 tests, from paired_evaluation.json; this script reproduces every p and adjusted p): smallest p = 0.000, significant after Holm: 6
- Model vs model within a strategy (4 tests, computed here): smallest p = 0.000, smallest Holm-adjusted p = 0.000, significant after Holm: 4

## Per query

- Pass in all 8 conditions: 8 of 70
- Fail in all 8 conditions: 10
    - 11@y_name@ASC:2 (Stacked Bar): {'illegal_chart': 3, 'invalid': 1, 'illegal_order': 3, 'illegal_data': 1}: Show all the ranks and the number of male and female faculty for each rank in a bar chart, rank by the Y in ascending.
    - 1317:1 (Bar): {'illegal_chart': 6, 'invalid': 2}: Which committees have delegates from the Democratic party, and count them by a bar chart
    - 1349@x_name@ASC:0 (Grouping Line): {'illegal_chart': 3, 'invalid': 1, 'illegal_data': 4}: Draw a line chart about the change of the amount of Start_from over Start_from , and group by attribute Is_full_time and bin start_from by year, rank x axis in asc order.
    - 1690:3 (Scatter): {'illegal_data': 5, 'invalid': 3}: For those employees who do not work in departments with managers that have ids between 100 and 200, a scatter chart shows the correlation between  salary and  commission_pct .
    - 1741:0 (Scatter): {'illegal_chart': 4, 'invalid': 2, 'illegal_data': 2}: For those employees who did not have any job in the past, show me about the correlation between  salary and  commission_pct  in a scatter chart.
    - 1746@x_name@ASC:1 (Line): {'illegal_chart': 3, 'illegal_data': 4, 'invalid': 1}: For those employees who did not have any job in the past, return a line chart about the change of salary over hire_date , and I want to sort by the X-axis in ascending.
    - 2005:0 (Grouping Line): {'illegal_data': 8}: Give me a line chart to show the trend of the amount of each payment of different payment methods, ordered by the payment date in ascending order.
    - 2781:0 (Grouping Line): {'invalid': 4, 'illegal_data': 4}: Find players with a overall rating greater than or equal to 75 and use line chart to show the trend in the year of birth for players with different foot preferences.
    - 4029:0 (Grouping Line): {'illegal_data': 6, 'invalid': 2}: A line chart depicting the count of players born from 1980 to 1989 (including 1980, excluding 1990), categorized by their preferred foot. Bin the birthday by year.
    - 942@x_name@DESC:0 (Grouping Line): {'illegal_data': 7, 'invalid': 1}: How many accounts are opened in each year? Show a group line chart that group by other account details, and could you order by the x axis in asc?

## Pass rate by feature, pooled over all 8 conditions

- chart_type: Bar: 55/80 (68.8%); Grouping Line: 24/80 (30.0%); Grouping Scatter: 65/80 (81.2%); Line: 57/80 (71.2%); Pie: 54/80 (67.5%); Scatter: 40/80 (50.0%); Stacked Bar: 47/80 (58.8%)
- hardness: Easy: 143/184 (77.7%); Extra Hard: 30/80 (37.5%); Hard: 72/144 (50.0%); Medium: 97/152 (63.8%)
- join: False: 258/408 (63.2%); True: 84/152 (55.3%)
- multi_table: False: 258/400 (64.5%); True: 84/160 (52.5%)
- sort: False: 231/368 (62.8%); True: 111/192 (57.8%)
- binning: False: 325/496 (65.5%); True: 17/64 (26.6%)
- three_channels: False: 206/320 (64.4%); True: 136/240 (56.7%)

## Code that names a CSV it was not given

Names are compared ignoring case. "Run failed" means the sandbox stopped because that file was missing.

- meta-llama_llama-3.3-70b-instruct-api S2 1632@y_name@ASC:2 (invalid): names appointment, physician; given departments, employees; run failed on physician
- meta-llama_llama-3.3-70b-instruct-api S2 1384@y_name@ASC:0 (invalid): names departments, employees; given city; run failed on departments
- meta-llama_llama-3.3-70b-instruct-api S2 988@x_name@DESC:0 (invalid): names city; given accounts, customers; run failed on city
- meta-llama_llama-3.3-70b-instruct-api S2 1317:1 (invalid): names accounts, customers; given election, party; run failed on customers
- meta-llama_llama-3.3-70b-instruct-api S2 406@x_name@ASC:0 (invalid): names election, party; given people; run failed on party
- meta-llama_llama-3.3-70b-instruct-api S2 4026:0 (invalid): names home_game; given chip_model; run failed on home_game
- meta-llama_llama-3.3-70b-instruct-api S2 4029:0 (invalid): names chip_model; given player, player_attributes; run failed on chip_model
- meta-llama_llama-3.3-70b-instruct-api S2 4008:0 (invalid): names products; given cars_data; run failed on products
- meta-llama_llama-3.3-70b-instruct-api S2 540:2 (invalid): names phone; given student; run failed on phone
- meta-llama_llama-3.3-70b-instruct-api S2 1214:0 (invalid): names storm; given dorm; run failed on storm
- meta-llama_llama-3.3-70b-instruct-api S2 539:0 (invalid): names dorm; given student; run failed on dorm
- meta-llama_llama-3.3-70b-instruct-api S2 2299:0 (invalid): names student; given manufacturers, products; run failed on student
- meta-llama_llama-3.3-70b-instruct-api S2 1556:2 (invalid): names products; given employees; run failed on products
- meta-llama_llama-3.3-70b-instruct-api S2 1254@x_name@ASC:1 (invalid): names employees; given student_course_enrolment, student_tests_taken; run failed on employees
- meta-llama_llama-3.3-70b-instruct-api S2 1835@x_name@ASC:0 (invalid): names student_course_enrolment; given employees; run failed on student_course_enrolment
- meta-llama_llama-3.3-70b-instruct-api S2 2350:0 (invalid): names events; given photos; run failed on events
- meta-llama_llama-3.3-70b-instruct-api S2 2564:0 (invalid): names photos; given phone, screen_mode; run failed on photos
- meta-llama_llama-3.3-70b-instruct-api S2 2708:1 (invalid): names affected_region, storm; given school; run failed on storm
- meta-llama_llama-3.3-70b-instruct-api S2 1972:0 (invalid): names school; given rooms; run failed on school
- meta-llama_llama-3.3-70b-instruct-api S2 1690:3 (invalid): names rooms; given departments, employees; run failed on rooms
- meta-llama_llama-3.3-70b-instruct-api S2 399:1 (invalid): names departments, employees; given candidate; run failed on departments
- meta-llama_llama-3.3-70b-instruct-api S2 354:4 (invalid): names candidate; given body_builder; run failed on candidate
- meta-llama_llama-3.3-70b-instruct-api S2 1574:3 (invalid): names products; given employees; run failed on products
- meta-llama_llama-3.3-70b-instruct-api S2 1465:0 (invalid): names employees; given student; run failed on employees
- meta-llama_llama-3.3-70b-instruct-api S2 1611:2 (invalid): names student; given employees; run failed on student
- meta-llama_llama-3.3-70b-instruct-api S2 62:0 (invalid): names employees; given student; run failed on employees
- meta-llama_llama-3.3-70b-instruct-api S2 1741:0 (invalid): names student; given employees; run failed on student
- meta-llama_llama-3.3-70b-instruct-api S2 558@x_name@ASC:0 (invalid): names affected_region, region; given class, course, employee, professor; run failed on region
- meta-llama_llama-3.3-70b-instruct-api S2 2750:0 (invalid): names class, course, employee, professor; given captain; run failed on class
- meta-llama_llama-3.3-70b-instruct-api S2 4002:0 (invalid): names captain; given student; run failed on captain
- meta-llama_llama-3.3-70b-instruct-api S2 194:0 (invalid): names student; given student_addresses; run failed on student
- meta-llama_llama-3.3-70b-instruct-api S2 201:1 (invalid): names buildings; given student_addresses; run failed on buildings
- meta-llama_llama-3.3-70b-instruct-api S2 4019:0 (invalid): names student_addresses; given actual_order_products, actual_orders, products; run failed on student_addresses
- meta-llama_llama-3.3-70b-instruct-api S2 11@y_name@ASC:2 (invalid): names actual_order_products, actual_orders, products; given faculty; run failed on actual_orders
- meta-llama_llama-3.3-70b-instruct-api S2 2600@y_name@ASC:0 (invalid): names faculty; given catalog_structure, catalogs; run failed on faculty
- qwen_qwen-2.5-coder-32b-instruct-api S2 1632@y_name@ASC:2 (invalid): names appointment, physician; given departments, employees; run failed on physician
- qwen_qwen-2.5-coder-32b-instruct-api S2 4029:0 (invalid): names chip_model; given player, player_attributes; run failed on chip_model
- qwen_qwen-2.5-coder-32b-instruct-api S2 540:2 (invalid): names chip_model; given student; run failed on chip_model
- qwen_qwen-2.5-coder-32b-instruct-api S2 2634:0 (invalid): names dorm; given institution; run failed on dorm
- qwen_qwen-2.5-coder-32b-instruct-api S2 1214:0 (invalid): names chip_model; given dorm; run failed on chip_model
- qwen_qwen-2.5-coder-32b-instruct-api S2 868:3 (invalid): names chip_model; given customer_orders, order_items, products; run failed on chip_model
- qwen_qwen-2.5-coder-32b-instruct-api S2 1556:2 (invalid): names payments; given employees; run failed on payments
- qwen_qwen-2.5-coder-32b-instruct-api S3 1746@x_name@ASC:1 (illegal_data): names job_history; given employees; run did not fail on it

## Answers in one call that read another query's table or repeat another answer

- meta-llama_llama-3.3-70b-instruct S2 batch_02 1384@y_name@ASC:0: reads a table given to 1632@y_name@ASC:2
- meta-llama_llama-3.3-70b-instruct S2 batch_02 988@x_name@DESC:0: reads a table given to 1384@y_name@ASC:0
- meta-llama_llama-3.3-70b-instruct S2 batch_02 1317:1: reads a table given to 988@x_name@DESC:0
- meta-llama_llama-3.3-70b-instruct S2 batch_02 406@x_name@ASC:0: reads a table given to 1317:1
- meta-llama_llama-3.3-70b-instruct S2 batch_03 4029:0: reads a table given to 4026:0
- meta-llama_llama-3.3-70b-instruct S2 batch_06 539:0: reads a table given to 1214:0
- meta-llama_llama-3.3-70b-instruct S2 batch_06 2299:0: reads a table given to 539:0
- meta-llama_llama-3.3-70b-instruct S2 batch_08 1254@x_name@ASC:1: reads a table given to 1556:2, 1746@x_name@ASC:1, 1835@x_name@ASC:0, 1869@x_name@ASC:0
- meta-llama_llama-3.3-70b-instruct S2 batch_08 1835@x_name@ASC:0: reads a table given to 1254@x_name@ASC:1
- meta-llama_llama-3.3-70b-instruct S2 batch_09 2564:0: reads a table given to 2350:0
- meta-llama_llama-3.3-70b-instruct S2 batch_11 1972:0: reads a table given to 2708:1
- meta-llama_llama-3.3-70b-instruct S2 batch_11 1690:3: reads a table given to 1972:0
- meta-llama_llama-3.3-70b-instruct S2 batch_11 399:1: reads a table given to 1690:3
- meta-llama_llama-3.3-70b-instruct S2 batch_11 354:4: reads a table given to 399:1
- meta-llama_llama-3.3-70b-instruct S2 batch_12 1465:0: reads a table given to 1574:3, 1611:2, 1741:0
- meta-llama_llama-3.3-70b-instruct S2 batch_12 1611:2: reads a table given to 1465:0, 62:0
- meta-llama_llama-3.3-70b-instruct S2 batch_12 62:0: reads a table given to 1574:3, 1611:2, 1741:0
- meta-llama_llama-3.3-70b-instruct S2 batch_12 1741:0: reads a table given to 1465:0, 62:0
- meta-llama_llama-3.3-70b-instruct S2 batch_13 2750:0: reads a table given to 558@x_name@ASC:0
- meta-llama_llama-3.3-70b-instruct S2 batch_13 4002:0: reads a table given to 2750:0
- meta-llama_llama-3.3-70b-instruct S2 batch_13 194:0: reads a table given to 4002:0
- meta-llama_llama-3.3-70b-instruct S2 batch_14 201:1: reads a table given to 4017:0
- meta-llama_llama-3.3-70b-instruct S2 batch_14 4019:0: reads a table given to 201:1
- meta-llama_llama-3.3-70b-instruct S2 batch_14 11@y_name@ASC:2: reads a table given to 4019:0
- meta-llama_llama-3.3-70b-instruct S2 batch_14 2600@y_name@ASC:0: reads a table given to 11@y_name@ASC:2
- qwen_qwen-2.5-coder-32b-instruct S2 batch_03 4029:0: reads a table given to 4026:0
- qwen_qwen-2.5-coder-32b-instruct S2 batch_05 540:2: reads a table given to 4027:0
- qwen_qwen-2.5-coder-32b-instruct S2 batch_07 2634:0: reads a table given to 1214:0
- qwen_qwen-2.5-coder-32b-instruct S2 batch_08 1214:0: reads a table given to 4027:0
- qwen_qwen-2.5-coder-32b-instruct S2 batch_09 1556:2: reads a table given to 2015:1
- qwen_qwen-2.5-coder-32b-instruct S2 batch_13 868:3: reads a table given to 4027:0
- qwen_qwen-2.5-coder-32b-instruct S2 batch_17 1574:3: same code as 1611:2
- qwen_qwen-2.5-coder-32b-instruct S2 batch_17 1465:0: same code as 62:0
- qwen_qwen-2.5-coder-32b-instruct S2 batch_17 1611:2: same code as 1574:3
- qwen_qwen-2.5-coder-32b-instruct S2 batch_17 62:0: same code as 1465:0

## SQL that reads a table VisEval does not give the model

- Whole benchmark: 14 charts, 31 of 2524 queries, 27 in the evaluation split
- In this run: 2 charts: 1741, 1746@x_name@ASC
