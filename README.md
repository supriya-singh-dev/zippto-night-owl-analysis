# Zippto Night Owl (India AI Open, Round 2)

- `solve_night_owl.py`: cleaning and all 12 answers (writes `answers.csv` and dashboard summaries)
- `app.py`: Streamlit dashboard

Run: put the dataset CSVs in this folder, then `python solve_night_owl.py` and `streamlit run app.py`.

Cleaning: UTC rows converted to IST, city spellings merged, duplicate order_ids removed, test orders removed,
refund rows linked through the `-R` suffix.

Assumption: contribution margin follows the `cost_sheet.json` formula, so refunds are not deducted in it.
