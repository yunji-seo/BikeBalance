# Data terms and attribution

Reviewed for this noncommercial MIT 1.125 software study on November 18, 2026. Provider terms apply separately from the project code. This notice does not relicense third-party data.

## Included offline fixtures

- **Bluebikes/Lyft:** `src/bikebalance/data/cambridge_stations.csv` and the single GBFS information/status pair in `data/snapshots/2026-10-24/`. The manifest records original URLs, hashes and feed timestamps; a separate retrieval timestamp is unknown. The two feeds total approximately 817 KiB and retain their original bytes for integrity and fallback tests. Only the frozen 18 stations enter the model. The [Bluebikes Data License Agreement](https://bluebikes.com/data-license-agreement), sections 1 and 2(b), permits analysis and use in products/services and provides an exception for source material in noncommercial analyses, reports or studies to its restriction on standalone dataset publication. These files are included as an integrated demonstration/test fixture of this study, not as a historical data archive. Do not treat that exception as permission for unrelated bulk redistribution. [Operator system data](https://bluebikes.com/system-data)
- **City of Cambridge GIS:** `src/bikebalance/data/cambridge_streets.json` contains street-centerline segments cropped to the study bounds and rounded for map display. The [city's data dictionary](https://www.cambridgema.gov/gis/gisdatadictionary/trans/trans_centerlines) lists the [Public Domain Dedication and License 1.0](https://opendatacommons.org/licenses/pddl/1.0/). The source GeoJSON SHA-256 is `a1cc29bc667b4b8d0b28163b8d8719421a2a00accf352f57391f04a0992e3de9`. [Original layer](https://github.com/cambridgegis/cambridgegis_data/blob/main/Trans/Street_Centerlines/TRANS_Centerlines.geojson)

## Historical analysis inputs

Historical Bluebikes trips, CityBikes Parquet files, weather downloads, the Cambridge reconciliation extract and the joined station-hour database are excluded from Git. `analysis/fetch.py` retrieves the designated sources and checks `analysis/inputs.json`. Published outputs are figures and analytical summaries; they do not contain individual trip histories or the CityBikes database.

The final study also uses the October 2026 operator trip release and CityBikes availability file. `analysis/final_fetch.py` checks their exact URLs and SHA-256 values in `analysis/final_inputs.json`. The dashboard's `service_demo.json` and `final_validation.json` contain analytical forecasts, evaluated transfer plans, simulated losses and aggregated state-validation scores. They do not distribute individual trips, rider identifiers or the underlying availability database. November 26 is the recorded retrieval date for these October inputs.

**CityBikes attribution:** Bike-share data by CityBikes contributors and available from [https://data.citybik.es](https://data.citybik.es/). CityBikes contributors. (2026) Bike-share data retrieved from https://data.citybik.es. Its historical compilation is licensed under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Underlying operator terms also apply. Redistribution of a derived database has obligations beyond publishing analytical summaries; the local joined database is not included here.

The [source inventory](analysis/sources.md) also attributes Iowa Environmental Mesonet/ASOS weather, Cambridge trip data and MIT Registrar calendar facts, describes their uses and links the providers. No downloaded weather or city trip dataset is redistributed. The MIT dates used as features are listed explicitly in that report.

Future sustained GBFS collection is a proposed study, not an active service. Confirm current provider access rules, TTL/cache guidance and retention terms before starting it. Dataset URLs, terms and historical files may change; the recorded hashes detect revisions rather than silently substituting new inputs.
