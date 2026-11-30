import initSqlJs from 'sql.js';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import config from '../config/index.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// -- Statement wrapper (better-sqlite3 compatible API) --
class Statement {
  constructor(sql, sqlDbRef, onMutate = null) {
    this._sql = sql;
    this._sqlDb = sqlDbRef;
    this._onMutate = onMutate;
  }

  _prepare() {
    if (!this._sqlDb) return null;
    try {
      return this._sqlDb.prepare(this._sql);
    } catch (err) {
      console.error('[DB] prepare error:', err.message);
      console.error('[DB] SQL:', this._sql);
      return null;
    }
  }

  get(...params) {
    const stmt = this._prepare();
    if (!stmt) return undefined;
    try {
      if (params.length > 0) stmt.bind(params);
      if (stmt.step()) return stmt.getAsObject();
      return undefined;
    } finally {
      try { stmt.free(); } catch {}
    }
  }

  all(...params) {
    const stmt = this._prepare();
    if (!stmt) return [];
    const rows = [];
    try {
      if (params.length > 0) stmt.bind(params);
      while (stmt.step()) {
        rows.push(stmt.getAsObject());
      }
      return rows;
    } finally {
      try { stmt.free(); } catch {}
    }
  }

  run(...params) {
    const stmt = this._prepare();
    if (!stmt) return { changes: 0 };
    try {
      if (params.length > 0) stmt.bind(params);
      stmt.step();
      const changes = this._sqlDb ? this._sqlDb.getRowsModified() : 1;
      if (this._onMutate) this._onMutate();
      return { changes };
    } finally {
      try { stmt.free(); } catch {}
    }
  }
}

// -- Initialize --
const wasmPath = path.join(__dirname, '../../node_modules/sql.js/dist/sql-wasm.wasm');
const dbFile = path.resolve(config.dbPath);
const dir = path.dirname(dbFile);
if (!fs.existsSync(dir)) fs.mkdirSync(dir, { recursive: true });

const SQL = await initSqlJs({ locateFile: () => wasmPath });

let sqlDb;
if (fs.existsSync(dbFile)) {
  const buffer = fs.readFileSync(dbFile);
  sqlDb = new SQL.Database(buffer);
} else {
  sqlDb = new SQL.Database();
}

sqlDb.exec('PRAGMA foreign_keys = ON');

// -- Auto-save DB to disk --
let dirty = false;
let txDepth = 0;

function save() {
  if (!dirty || txDepth > 0) return;
  try {
    const data = sqlDb.export();
    // sql.js export() resets connection pragmas; restore foreign_keys enforcement immediately
    sqlDb.exec('PRAGMA foreign_keys = ON');
    const tmpFile = `${dbFile}.tmp.${process.pid}`;
    fs.writeFileSync(tmpFile, Buffer.from(data));
    fs.renameSync(tmpFile, dbFile);
    dirty = false;
  } catch (err) {
    console.error('[DB] save error:', err.message);
  }
}

setInterval(save, 5000).unref();
process.on('exit', () => save());

function markDirty() { dirty = true; }

// -- Wrapper --
class Database {
  prepare(sql) {
    return new Statement(sql, sqlDb, markDirty);
  }

  exec(sql) {
    sqlDb.exec(sql);
    markDirty();
  }

  transaction(fn) {
    return (...args) => {
      const sp = `sp_${txDepth}`;
      sqlDb.exec(txDepth === 0 ? 'BEGIN' : `SAVEPOINT ${sp}`);
      txDepth++;
      try {
        const result = fn(...args);
        txDepth--;
        sqlDb.exec(txDepth === 0 ? 'COMMIT' : `RELEASE SAVEPOINT ${sp}`);
        markDirty();
        return result;
      } catch (err) {
        txDepth = Math.max(0, txDepth - 1);
        try {
          sqlDb.exec(txDepth === 0 ? 'ROLLBACK' : `ROLLBACK TO SAVEPOINT ${sp}`);
        } catch {}
        throw err;
      }
    };
  }

  close() { save(); sqlDb.close(); }
}

const db = new Database();
export default db;
