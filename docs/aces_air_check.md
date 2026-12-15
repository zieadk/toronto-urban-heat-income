# ACES air-temperature check: is surface-hot also air-hot?

2026-10-15. A check for the Discussion. It does not change the analysis target or any decision.

**Question.** Our heat measure is surface temperature (Landsat LST). Do neighbourhoods that are hot at the surface also have warmer air? Toronto has only three active Environment Canada stations (two of them hourly), and the 114-sensor network (Li et al. 2026) has not shared its data. The one open source with air temperature spread across the city is Environment Canada's **GTA ACES mobile surveys** (2022, 2023). A vehicle drove greenhouse-gas survey routes and logged GPS position and air temperature every second.

**Answer: mostly along the lakeshore; too sparse to test inland.**
- Across the 35 neighbourhoods with enough data, air and surface heat agree at r = 0.40–0.58.
- Most of that comes from the lake: waterfront neighbourhoods are cool in both.
- With distance to the lake taken out, r = 0.12–0.31.
- Inland neighbourhoods only (more than 3 km from the lake, 25 of them): r = −0.10 to 0.05, so no relationship either way.

## Data

- **GTA ACES mobile surveys 2022 and 2023** (Ars, Gillespie, Sambay & Vogel; Environment and Climate Change Canada; Open Government Licence – Canada).
  - Air temperature is the Airmar 220-WX `temp` column. `amb` is the LI-COR's internal reading, about 55 °C, not ambient air.
  - Downloaded by the script to `data/interim/aces/` (gitignored).
- **Summer drives:** 11 days (June–August): 4 in 2022, 7 in 2023. Only 6 of them cover much of Toronto (23 June and 23 July 2022; 14 and 26 July, 2 and 9 August 2023). The rest stayed mostly outside the city.

| Day | EDT | Readings in Toronto (10 s) | Neighbourhoods |
|---|---|---|---|
| 2022-06-23 | 10:04–17:41 | 672 | 14 |
| 2022-07-04 | 08:26–15:57 | 16 | 2 |
| 2022-07-22 | 14:11–18:18 | 46 | 2 |
| 2022-07-23 | 08:20–15:15 | 504 | 14 |
| 2023-07-14 | 13:26–16:45 | 751 | 21 |
| 2023-07-26 | 12:28–15:42 | 1,020 | 31 |
| 2023-08-02 | 10:33–15:12 | 746 | 30 |
| 2023-08-09 | 10:02–15:47 | 1,591 | 30 |
| 2023-08-21 | 12:21–16:06 | 408 | 3 |
| 2023-08-28 | 13:02–17:55 | 57 | 2 |
| 2023-08-31 | 10:10–17:59 | 37 | 2 |

## Method (`scripts/aces_air_check.py`)

1. Keep readings from 10:00–17:00 EDT, while moving (> 5 km/h), thinned to one every 10 s, and inside the 158 neighbourhoods.
2. Turn each reading into an anomaly against its own drive day, so hot and mild days can be pooled. Two versions:
   - minus the day's mean;
   - minus the day's linear trend over time, which also removes the afternoon warming along the route.
3. Average per neighbourhood. Keep neighbourhoods with ≥ 30 readings (5 minutes of driving), which leaves 35.
4. Compare with `heat_anomaly_c` three ways: overall, with log distance to the lake partialled out, and inland only.

Per-neighbourhood values: `data/derived/aces_air_hood.csv`.

## Results (35 neighbourhoods)

| Air anomaly | r with surface heat | Lake distance partialled out | Inland only (n = 25) | r with lake distance |
|---|---|---|---|---|
| minus day mean | 0.40 | 0.12 | −0.10 | 0.22 |
| minus day trend | 0.58 | 0.31 | 0.05 | 0.42 |

- **Coolest air (day-mean version):** waterfront neighbourhoods (Fort York-Liberty Village, South Parkdale, St Lawrence-East Bayfront, High Park-Swansea, the Beaches, South Riverdale, Harbourfront-CityPlace), about −0.8 to −1.6 °C. These are cool at the surface too.
- **Clear mismatches inland:**
  - Humber Summit is our hottest surface neighbourhood (+4.0 °C) but cool in these air readings (−1.1 °C).
  - Casa Loma is cool at the surface (−1.7 °C) but warm in the air (+1.0 °C).
- **Harbourfront-CityPlace,** a tower neighbourhood, is cool in the air too on these afternoons, probably the lake breeze. Li et al.'s hottest downtown sensors sit further inland. With this little data, nothing should be built on that.

## Reading it

- The open air data agree with our surface pattern mainly along the lakeshore.
- They cannot test whether surface-hot inland neighbourhoods also have warmer air:
  - Coverage is 35 neighbourhoods, most on 1–4 drive days.
  - Routes were chosen for greenhouse-gas sources, not neighbourhoods.
  - The vehicle measures road air in traffic.
  - Drives are on different days and times from our Landsat passes, and 2022 is a year before them.
- So this neither supports nor contradicts the main result. It confirms the lakeshore is cooler in the air as well, and it repeats the case for neighbourhood-level air data (Li et al. 2026) in future work.

## Reproduce

```bash
uv run scripts/aces_air_check.py
```
