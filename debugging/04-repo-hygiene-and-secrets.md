# Repo Hygiene And Secrets

## Tracked sensitive/local files

The following files are currently tracked or present in the repo and should be
reviewed before sharing with a wider team or deploying:

| File | Risk | Recommendation |
| --- | --- | --- |
| `pranataru-ai/service-account.json` | Google service account credential. | Remove from git, rotate the key, distribute via secret manager or local `.env`. |
| `pranataru-ai/.env` | Local config; may contain endpoints/keys. | Do not commit real secrets. Keep only `.env.example` in shared repo. |
| `pranataru-server/.env` | Local backend config. | Same as above. |
| `pranataru-fe/.env` | Local frontend config. | Only expose public frontend env values. |
| `hardware/.env.local` | Local hardware config. | Remove from git; keep `config.example.env`. |
| `pranataru-server/data/pranataru.db` | Local mutable SQLite state. | Prefer generated DB from migrations/seeds, or commit a clearly named demo fixture only. |
| `hardware/data/gateway.db` | Local hardware state. | Keep ignored and local-only. |

Important: if `service-account.json` has ever been committed or shared, assume
the key is exposed. Rotate it in Google Cloud before production.

## `.gitignore` observations

Status 2026-07-09: `.gitignore` sudah diubah agar `.env`, `.env.*`,
`service-account.json`, dan SQLite DB lokal di-ignore untuk file baru.

Sebelumnya `.gitignore` intentionally allowed `.env` files:

```text
!.env
!.env.*
!.env.example
```

That is convenient for demos, but risky for production/team sharing. Suggested
production policy:

```text
.env
.env.*
!.env.example
```

Then provide a setup script or README for teammates.

Catatan penting: file yang sudah tracked oleh git tetap tracked sampai
di-untrack dari index. Karena itu sebelum share repo, jalankan proses untrack
di git untuk file sensitif/lokal yang masih tracked.

## Large/local artifacts

Not appropriate for source control or production image:

- `node_modules/`
- `pranataru-ai/myenv/`
- `pranataru-ai/.venv/`
- `vendor/`
- `pranataru-fe/dist/`
- `__pycache__/`
- `gambar tanaman-20260708T162748Z-3-001.zip`

`images/tanaman/` and `jurnal/*.pdf` may be valid product data, but decide
explicitly:

- keep in repo if they are required offline/demo assets and license is clear
- move to object storage/CDN if production deploy size matters
- keep only metadata/manifest if the team should fetch them separately

## Production config recommendation

Use env-driven configuration:

- AI:
  - `AI_GEE_PROJECT`
  - `GOOGLE_APPLICATION_CREDENTIALS` or mounted secret path
  - `AI_LLM_PROVIDER`
  - `AI_LLM_API_URL`
- Backend:
  - `NODE_ENV=production`
  - `PORT`
  - `CORS_ORIGIN`
  - `AI_SERVER_URL`
  - `DEVICE_API_KEYS`
- Frontend:
  - only `VITE_*` values that are safe for browser exposure

Do not ship service account JSON inside frontend or static assets.
