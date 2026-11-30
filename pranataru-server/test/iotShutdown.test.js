import test from 'node:test';
import assert from 'node:assert/strict';

import * as iotService from '../src/services/iotService.js';


function pairedDevice(label) {
  const deviceId = `shutdown-test-${label}-${Date.now()}-${Math.random()}`;
  const registration = iotService.registerDevice(deviceId);
  const pairing = iotService.pairWithCode(registration.code, 'Test phone');
  assert.equal(pairing.ok, true);
  return { deviceId, sessionToken: pairing.session_token };
}


test('shutdown command is deduplicated and resolves after Pi ACK', async () => {
  const { deviceId } = pairedDevice('ack');
  const first = iotService.createShutdownCommand(deviceId);
  const duplicate = iotService.createShutdownCommand(deviceId);

  assert.equal(duplicate.id, first.id);
  assert.equal(iotService.getPendingShutdownCommand(deviceId)?.command_id, first.id);

  const waiting = iotService.waitForShutdownAck(first.id, 500);
  const acknowledged = iotService.acknowledgeShutdownCommand(deviceId, first.id);
  const accepted = await waiting;

  assert.equal(acknowledged?.status, 'accepted');
  assert.equal(accepted?.id, first.id);
  assert.equal(iotService.createShutdownCommand(deviceId).id, first.id);
  assert.equal(iotService.getPendingShutdownCommand(deviceId), null);
  iotService.unpair(deviceId);
});


test('shutdown timeout can be cancelled without removing pairing', async () => {
  const { deviceId, sessionToken } = pairedDevice('timeout');
  const command = iotService.createShutdownCommand(deviceId);
  const accepted = await iotService.waitForShutdownAck(command.id, 10);

  assert.equal(accepted, null);
  assert.equal(iotService.cancelShutdownCommand(deviceId, command.id), true);
  assert.equal(iotService.validateSession(sessionToken), deviceId);
  iotService.unpair(deviceId);
});


test('a different device cannot acknowledge the command', () => {
  const owner = pairedDevice('owner');
  const other = pairedDevice('other');
  const command = iotService.createShutdownCommand(owner.deviceId);

  assert.equal(iotService.acknowledgeShutdownCommand(other.deviceId, command.id), null);
  assert.equal(iotService.getPendingShutdownCommand(owner.deviceId)?.command_id, command.id);
  iotService.unpair(owner.deviceId);
  iotService.unpair(other.deviceId);
});
