import test from 'node:test';
import assert from 'node:assert/strict';
import db from '../src/database/connection.js';
import * as deviceService from '../src/services/deviceService.js';

test('PRAGMA foreign_keys remains ON and nested transactions commit cleanly', () => {
  const fkInitial = db.prepare('PRAGMA foreign_keys').get();
  assert.equal(fkInitial.foreign_keys, 1);

  db.exec('CREATE TEMP TABLE IF NOT EXISTS _verif_tx (id INTEGER PRIMARY KEY, val TEXT)');
  db.exec('DELETE FROM _verif_tx');

  const outerTx = db.transaction(() => {
    db.prepare('INSERT INTO _verif_tx (val) VALUES (?)').run('outer');
    const innerTx = db.transaction(() => {
      db.prepare('INSERT INTO _verif_tx (val) VALUES (?)').run('inner');
    });
    innerTx();
  });
  outerTx();

  const count = db.prepare('SELECT COUNT(*) AS c FROM _verif_tx').get();
  assert.equal(count.c, 2);

  const fkAfter = db.prepare('PRAGMA foreign_keys').get();
  assert.equal(fkAfter.foreign_keys, 1);
});

test('deviceService.listWithStatus masks plaintext api_key', () => {
  const devices = deviceService.listWithStatus();
  for (const dev of devices) {
    assert.equal('api_key' in dev, false, 'Plaintext api_key must never be exposed');
    if (dev.api_key_masked) {
      assert.match(dev.api_key_masked, /\*\*\*\*/);
    }
  }
});

