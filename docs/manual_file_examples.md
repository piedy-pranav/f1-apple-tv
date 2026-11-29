# Manual files: example rows

The files in `data/reference/` ship with headers only. To fill one in, copy a row from below,
**check it, and add a `source_url`**. The build fails on a data row without a `source_url`,
on a duplicate key, or on an unknown `access_type`. These examples are unverified.

Keys: `race_exceptions_manual.csv` (season, round), `treatment_manual.csv` (country_code, season),
`viewership_us_manual.csv` (season, round).

**`race_exceptions_manual.csv`**
```csv
season,round,us_free_to_watch,us_simulcast_partner,us_tubi_altcast,source_url,notes
2026,5,false,Netflix,false,,Canadian GP simulcast on Netflix (verify URL)
2026,8,true,,false,,Austrian GP free to all US viewers in Apple TV app (verify URL)
```

**`treatment_manual.csv`**
```csv
country_code,season,broadcaster_primary,access_type,fta_races,f1tv_pro_available,source_url,notes
US,2023,ESPN/ABC,pay_tv_plus_some_fta,,true,,
US,2024,ESPN/ABC,pay_tv_plus_some_fta,,true,,
US,2025,ESPN/ABC,pay_tv_plus_some_fta,,true,,
US,2026,Apple TV,subscription_streaming_exclusive,,false,,F1 TV Premium bundled into Apple TV; standalone US F1 TV discontinued
GB,2023,Sky Sports,pay_tv,,true,,
IN,2023,F1 TV,subscription_streaming,,true,,FanCode from 2024
IN,2024,FanCode,subscription_streaming,,true,,
```
`access_type` must be one of: `free_to_air, pay_tv, pay_tv_plus_some_fta, subscription_streaming, subscription_streaming_exclusive, mixed`.

**`viewership_us_manual.csv`**
```csv
season,round,race_name,network,avg_viewers,peak_viewers,measurement,source_url,notes
2025,24,Abu Dhabi Grand Prix,ESPN,1500000,1800000,Nielsen Big Data + Panel,,
```

Validation in the build scripts: fail with a clear message if a manual file has an unknown `access_type`, a duplicate key, or a missing `source_url`. Empty files (header only) are allowed and produce null columns.
