import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import db from './connection.js';

const quiet = process.argv.includes('--quiet') || process.argv.includes('-q');
const log = (...args) => {
  if (!quiet) console.log(...args);
};

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const seedsDir = path.join(__dirname, 'seeds');

const files = fs.readdirSync(seedsDir)
  .filter(f => f.endsWith('.sql'))
  .sort();

const seedTransaction = db.transaction(() => {
  // Clear existing data in reverse FK order
  db.exec('DELETE FROM recommendations');
  db.exec('DELETE FROM scores');
  db.exec('DELETE FROM photos');
  db.exec('DELETE FROM ndvi_logs');
  db.exec('DELETE FROM readings');
  db.exec('DELETE FROM locations');
  db.exec('DELETE FROM devices');

  for (const file of files) {
    const sql = fs.readFileSync(path.join(seedsDir, file), 'utf-8');
    db.exec(sql);
    log(`  OK   ${file}`);
  }
});

log('Seeding database...');
seedTransaction();
log('Seed complete.');
