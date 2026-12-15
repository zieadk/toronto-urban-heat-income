"""Turn the wide 2021 neighbourhood census spreadsheet into one row per neighbourhood.
"""

import csv
import openpyxl

SRC = "data/raw/neighbourhood-profiles/nbhd_2021_census_profile_full_158model.xlsx"
OUT = "data/interim/demographics_2021.csv"

# Row labels in column A. Income is the household figure; the individual-income row is per person.
NUMBER_ROW = "Neighbourhood Number"
POPULATION_ROW = "Total - Age groups of the population - 25% sample data"
MEDIAN_INCOME_ROW = "  Median total income of household in 2020 ($)"
LOW_INCOME_PCT_ROW = "Prevalence of low income based on the Low-income measure, after tax (LIM-AT) (%)"


def main():
    wb = openpyxl.load_workbook(SRC, read_only=True, data_only=True)
    ws = wb["hd2021_census_profile"]

    wanted = {NUMBER_ROW, POPULATION_ROW, MEDIAN_INCOME_ROW, LOW_INCOME_PCT_ROW}
    by_label = {}
    seen = {}
    for row in ws.iter_rows(values_only=True):
        label = row[0]
        if label in wanted:
            seen[label] = seen.get(label, 0) + 1
            by_label[label] = row[1:]

    missing = wanted - by_label.keys()
    if missing:
        raise SystemExit(f"Expected rows not found in sheet: {missing}")
    dupes = {label: n for label, n in seen.items() if n > 1}
    if dupes:
        raise SystemExit(f"Row label(s) matched more than once, extraction is ambiguous: {dupes}")

    numbers = by_label[NUMBER_ROW]
    n = len(numbers)

    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["neighbourhood_id", "census_year", "population", "low_income_pct", "median_income"])
        for i in range(n):
            w.writerow([
                int(numbers[i]),
                2021,
                by_label[POPULATION_ROW][i],
                by_label[LOW_INCOME_PCT_ROW][i],
                by_label[MEDIAN_INCOME_ROW][i],
            ])

    print(f"Wrote {n} rows to {OUT}")


if __name__ == "__main__":
    main()
