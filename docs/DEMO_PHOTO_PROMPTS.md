# PranaTaru Demo Photo Prompts

Use these prompts to generate or collect five representative photos for the upload demo.

Keep filenames simple:

- `urban.jpg`
- `pantai.jpg`
- `desa.jpg`
- `hotel.jpg`
- `hutan.jpg`

## Urban

Prompt:

```text
Street-level environmental photo of a dense Indonesian urban roadside, asphalt and concrete ground, buildings close together, sparse vegetation, visible traffic corridor, daylight, realistic phone camera photo.
```

Expected result:

- area type: `urban`
- likely ground: paved concrete/asphalt
- useful demo story: high PM2.5, low vegetation, urgent greening.

## Pantai

Prompt:

```text
Realistic coastal environment photo in Bali, sandy ground, sea or coastline visible, bright sunlight, sparse coastal vegetation, open beach edge, phone camera style.
```

Expected result:

- area type: `pantai`
- likely ground: sand
- useful demo story: coastal plant recommendations and salt/wind tolerant species.

## Desa

Prompt:

```text
Rural Indonesian village environment photo, dirt path, small houses, mixed garden vegetation, grass patches, moderate sunlight, realistic outdoor phone camera photo.
```

Expected result:

- area type: `desa`
- likely ground: soil/grass
- useful demo story: moderate priority and agroforestry-style recommendations.

## Hotel

Prompt:

```text
Outdoor resort or hotel garden in Bali, paved walkway, landscaped tropical plants, poolside or villa courtyard, partial shade, realistic hospitality environment photo.
```

Expected result:

- area type: `hotel`
- likely ground: tile/paved surface
- useful demo story: tourism area, aesthetic shade and low-maintenance plant recommendation.

## Hutan

Prompt:

```text
Tropical forest environment photo in Indonesia, dense green canopy, natural soil ground, shade, many trees and undergrowth, realistic field photo.
```

Expected result:

- area type: `hutan`
- likely ground: soil/mulch
- useful demo story: low-priority green baseline and conservation framing.

## Demo Notes

- Use real photos if possible; generated photos are acceptable for rehearsing the flow.
- Avoid screenshots, illustrations, maps, or photos dominated by people/vehicles.
- The upload toast must show `vision_source=clip` for the stronger multimodal claim.
- If the source shows `heuristic`, say the fallback path is active and do not claim CLIP is running.
