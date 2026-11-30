# Laporan Distribusi Dataset — Green Priority Score

Sumber: `data/synthetic_training.csv` (100,000 baris, 16 kolom)

## Ringkasan statistik

|                   |   count |   mean |    std |    min |    25% |    50% |    75% |     max |   skew |   missing |
|:------------------|--------:|-------:|-------:|-------:|-------:|-------:|-------:|--------:|-------:|----------:|
| pm25_avg          |  100000 | 29.259 | 26.483 |  5     | 10.562 | 17.751 | 38.34  | 144.146 |  1.395 |         0 |
| pm25_max          |  100000 | 45.887 | 43.926 |  5.005 | 15.293 | 27.554 | 63.865 | 621.373 |  2.007 |         0 |
| pm25_min          |  100000 | 18.796 | 21.867 |  0     |  4.846 | 10.485 | 23.789 | 134.952 |  1.792 |         0 |
| pm25_std          |  100000 |  7.781 |  7.073 | -6.773 |  2.447 |  5.383 | 13.071 |  35.489 |  0.978 |         0 |
| ndvi_value        |  100000 |  0.167 |  0.162 | -0.2   |  0.058 |  0.147 |  0.248 |   0.9   |  0.858 |         0 |
| ndvi_trend        |  100000 |  0     |  0.05  | -0.219 | -0.034 |  0     |  0.034 |   0.235 | -0.004 |         0 |
| hour_of_day       |  100000 | 11.491 |  6.923 |  0     |  5     | 11     | 17     |  23     |  0.004 |         0 |
| day_of_week       |  100000 |  2.989 |  2     |  0     |  1     |  3     |  5     |   6     |  0.009 |         0 |
| reading_count_24h |  100000 | 16.48  |  4.024 | 10     | 13     | 16     | 20     |  23     |  0.012 |         0 |
| score             |  100000 | 28.993 | 12.414 |  0     | 20.5   | 25.6   | 34.7   |  84.4   |  1.013 |         0 |

## Distribusi status

| Status | Jumlah | Persentase |
|---|---|---|
| Rendah | 81,824 | 81.8% |
| Sedang | 17,994 | 18.0% |
| Tinggi | 182 | 0.2% |

## Distribusi area_type

| Area | Jumlah | Persentase |
|---|---|---|
| pantai | 41,142 | 41.1% |
| urban | 38,254 | 38.3% |
| desa | 17,648 | 17.6% |
| hutan | 2,956 | 3.0% |

## Korelasi tiap fitur terhadap score (diurutkan)

| Fitur | Korelasi |
|---|---|
| pm25_avg | 0.927 |
| pm25_min | 0.790 |
| pm25_max | 0.760 |
| pm25_std | 0.653 |
| area_type_pantai | -0.517 |
| area_type_urban | 0.496 |
| ndvi_value | -0.294 |
| area_type_hutan | -0.208 |
| area_type_desa | 0.127 |
| hour_of_day | -0.009 |
| day_of_week | -0.004 |
| ndvi_trend | -0.004 |
| reading_count_24h | 0.004 |
| area_type_hotel | nan |

## Figur

![Distribusi fitur & target](distributions.png)

![Correlation matrix](correlation_matrix.png)
