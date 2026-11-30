import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import db from './connection.js';

const quiet = process.argv.includes('--quiet') || process.argv.includes('-q');
const log = (...args) => {
  if (!quiet) console.log(...args);
};

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const migrationsDir = path.join(__dirname, 'migrations');

// Ensure tracking table exists
db.exec(`CREATE TABLE IF NOT EXISTS _migrations (
  name TEXT PRIMARY KEY,
  applied_at TEXT DEFAULT (datetime('now'))
)`);

const files = fs.readdirSync(migrationsDir)
  .filter(f => f.endsWith('.sql'))
  .sort();

const applied = new Set(
  db.prepare('SELECT name FROM _migrations').all().map(r => r.name)
);

const transaction = db.transaction(() => {
  for (const file of files) {
    if (applied.has(file)) {
      log(`  SKIP ${file} (already applied)`);
      continue;
    }
    const sql = fs.readFileSync(path.join(migrationsDir, file), 'utf-8');
    db.exec(sql);
    db.prepare('INSERT INTO _migrations (name) VALUES (?)').run(file);
    log(`  OK   ${file}`);
  }
});

log('Running migrations...');
transaction();
log('Migrations complete.');
