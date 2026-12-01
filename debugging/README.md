# PranaTaru Debugging Audit

Tanggal audit: 2026-07-09

Folder ini berisi hasil audit statis untuk persiapan production cleanup.
Tujuannya bukan menyimpan source production baru, tetapi menjadi tempat rapi
untuk semua temuan debugging, dead-code candidate, dan langkah cleanup sebelum
kode benar-benar dihapus atau dipindahkan.

## Isi laporan

- `01-dead-code-candidates.md`
  Kandidat dead code, file yatim, script dev, dependency yang tampak tidak
  dipakai, dan asset/state yang sebaiknya tidak masuk production.

- `02-debugging-code-inventory.md`
  Daftar `console.*`, `print`, logger verbose, mock/demo/fallback, dan pola
  catch/pass yang perlu dirapikan.

- `03-production-cleanup-plan.md`
  Rencana cleanup bertahap agar aman untuk dibagikan ke tim dan deploy.

- `04-repo-hygiene-and-secrets.md`
  Risiko repo hygiene: env, credential, database lokal, build output, venv,
  dan file besar.

## Catatan metode

Audit ini memakai:

- reachability import sederhana dari `pranataru-fe/src/main.jsx`
- reachability import sederhana dari `pranataru-server/src/server.js`
- reachability AST sederhana dari `pranataru-ai/app/main.py`
- pencarian pola `console.*`, `print`, `logger.*`, `debugger`, `TODO`,
  `FIXME`, `mock`, `demo`, `fallback`, `localhost`
- verifikasi build frontend: `npm run build`
- verifikasi Python compile: `python -m compileall`
- verifikasi backend syntax: `node --check`

Hasil reachability bersifat kandidat. File yang dipanggil secara dinamis,
dijalankan manual, atau dipakai dalam pengujian/training tetap perlu keputusan
produk sebelum dihapus.

