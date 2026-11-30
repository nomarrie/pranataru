# PranaTaru Production Data Sources

This document tracks online data sources that can raise PranaTaru from demo mode to pilot/production evidence.

## Implemented AI Endpoints

These endpoints are available on the AI server under `/api/v1/external`. They do not mutate local data.

| Need | Endpoint | Source | Production Note |
|---|---|---|---|
| Source readiness | `GET /external/status` | local config | Does not ping providers; hides secret values. |
| Weather | `GET /external/weather/nasa-power?lat=-8.65&lon=115.2167` | NASA POWER | Good for temperature, humidity, rainfall, wind, solar radiation context. |
| Modelled air quality | `GET /external/air-quality/open-meteo?lat=-8.65&lon=115.22` | Open-Meteo Air Quality | Modelled data, not ground-truth sensor data. |
| Public monitoring locations | `GET /external/air-quality/openaq/locations?lat=-8.65&lon=115.22` | OpenAQ | Needs API key for reliable access; coverage in Indonesia may be sparse. |
| Plant taxonomy match | `GET /external/species/gbif/match?name=Alstonia%20scholaris` | GBIF | Good for Latin-name validation and taxon keys. |
| Plant occurrence records | `GET /external/species/gbif/occurrences?scientific_name=Plumeria%20rubra&country=ID` | GBIF | Occurrence records are evidence of observations, not planting suitability. |

## Implemented Backend Proxy + Cache

These endpoints sit on the Node backend under `/api/v1/external`, proxy the AI external endpoints, and cache responses in `external_observations`.

| Need | Endpoint | Cache |
|---|---|---|
| Source readiness | `GET /api/v1/external/status` | no |
| Weather context | `GET /api/v1/external/weather?lat=-8.65&lon=115.2167` | yes |
| Air-quality context | `GET /api/v1/external/air-quality?lat=-8.65&lon=115.22` | yes |
| Location context bundle | `GET /api/v1/external/context?location_id=...` | yes |
| Plant taxonomy match | `GET /api/v1/external/species/match?name=Alstonia%20scholaris` | yes |

Cached rows include `provider`, `data_type`, `source_url`, `fetched_at`, `expires_at`, request JSON, and payload JSON. Scores also carry `external_context_json` so the UI can show which online sources were available at scoring time.

## Already Wired Separately

| Need | Existing Path | Source |
|---|---|---|
| NDVI point value | `/api/v1/gee/ndvi` | Sentinel-2 SR Harmonized via GEE |
| NDVI map layer | `/api/v1/gee/mapid` | MODIS NDVI via GEE |
| LST map layer | `/api/v1/gee/mapid/lst` | MODIS LST via GEE |
| NO2 map layer | `/api/v1/gee/mapid/no2` | Sentinel-5P NO2 via GEE |
| Slope/nightlights/water | `/api/v1/gee/mapid/*` | GEE datasets |

## Still Missing For Production

These are not solved by online APIs alone:

- Field labels for `priority_label`: low/medium/high with expert reasons.
- Real field photos with manual labels for area, soil, sunlight, moisture, and ground condition.
- Expert-reviewed plant catalog fields: water need, root risk, invasive risk, maintenance burden, and regional suitability.
- Carbon methodology per plant: min/max estimates, assumptions, survival rate, source URL.
- Official Indonesian air-quality access beyond public/modelled fallback sources.
- Official administrative and land-cover files if a ministry-grade source is required.

## Recommended Search Terms

Use these when looking for stronger sources:

- `KLHK ISPU API PM2.5 Indonesia`
- `BMKG PM2.5 kualitas udara API`
- `KLHK tutupan lahan shapefile`
- `BIG batas administrasi GeoJSON Indonesia`
- `BPS WebAPI kepadatan penduduk kabupaten`
- `tanaman lokal Bali kebutuhan air cahaya tanah nama latin`
- `carbon sequestration tropical tree species kg CO2 per year`
- `tanaman invasif Indonesia KLHK`

## Data Shapes To Collect

Location labels:

```csv
location_id,name,lat,lon,area_type,priority_label,label_reason,validated_by,validated_at
```

Field photos:

```csv
photo_id,location_id,file_path,area_type,soil,sunlight,moisture,ground,labeler,confidence,notes
```

Plant evidence:

```csv
plant_id,nama,nama_latin,gbif_taxon_key,category,area,sun,soil,moisture,water_need,root_risk,invasive_risk,co2_min,co2_max,source_url,evidence_level,validated_by
```

Starter templates are available in:

- `data/location_labels_template.csv`
- `data/field_photos_labels_template.csv`
- `data/plant_evidence_template.csv`
- `data/source_registry.json`
