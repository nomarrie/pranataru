#!/usr/bin/env node
import process from 'node:process';

const API_BASE = process.env.PRANATARU_API_BASE || 'http://localhost:3000/api/v1';
const API_KEY_HEADER = process.env.PRANATARU_API_KEY_HEADER || 'x-api-key';

const scenarios = {
  urban_spike: {
    label: 'Urban polusi tinggi - prioritas urgent',
    apiKey: 'pranataru-jakarta-pusat',
    lat: -6.2088,
    lon: 106.8456,
    sequence: [118, 126, 132, 141],
  },
  pantai_demo: {
    label: 'Pantai Bali - prioritas sedang/rendah dengan tanaman pesisir',
    apiKey: 'pranataru-denpasar',
    lat: -8.6529,
    lon: 115.2194,
    sequence: [42, 48, 55, 60],
  },
  desa_demo: {
    label: 'Desa/agroforestry - polusi sedang',
    apiKey: 'pranataru-yogyakarta',
    lat: -7.7956,
    lon: 110.3695,
    sequence: [45, 51, 58, 63],
  },
  hotel_demo: {
    label: 'Hotel/resort manual override demo',
    apiKey: 'pranataru-denpasar',
    lat: -8.7192,
    lon: 115.1686,
    sequence: [38, 44, 50, 56],
  },
  hutan_demo: {
    label: 'Hutan/green baseline - prioritas rendah',
    apiKey: 'pranataru-jayapura',
    lat: -2.5337,
    lon: 140.7028,
    sequence: [12, 16, 20, 24],
  },
};

function usage() {
  console.log(`PranaTaru demo sensor simulator

Usage:
  node scripts/demo-sensor.js <scenario> [--loop] [--delay-ms=2500]

Scenarios:
${Object.entries(scenarios).map(([key, s]) => `  ${key.padEnd(14)} ${s.label}`).join('\n')}

Environment:
  PRANATARU_API_BASE=http://localhost:3000/api/v1
  PRANATARU_API_KEY_HEADER=x-api-key
`);
}

function parseArgs(argv) {
  const scenario = argv[2];
  const loop = argv.includes('--loop');
  const delayArg = argv.find((arg) => arg.startsWith('--delay-ms='));
  const delayMs = delayArg ? Number(delayArg.split('=')[1]) : 2500;
  return { scenario, loop, delayMs: Number.isFinite(delayMs) ? delayMs : 2500 };
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function postReading(scenario, pm25) {
  const body = {
    pm25,
    lat: scenario.lat,
    lon: scenario.lon,
    recorded_at: new Date().toISOString(),
  };

  const response = await fetch(`${API_BASE}/readings`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      [API_KEY_HEADER]: scenario.apiKey,
    },
    body: JSON.stringify(body),
  });

  const json = await response.json().catch(() => ({}));
  if (!response.ok || !json.success) {
    throw new Error(json.error?.message || `HTTP ${response.status}`);
  }

  return json.data;
}

async function run() {
  const { scenario: scenarioName, loop, delayMs } = parseArgs(process.argv);
  if (!scenarioName || scenarioName === '--help' || scenarioName === '-h') {
    usage();
    return;
  }

  const scenario = scenarios[scenarioName];
  if (!scenario) {
    console.error(`Unknown scenario: ${scenarioName}\n`);
    usage();
    process.exitCode = 1;
    return;
  }

  console.log(`Scenario: ${scenario.label}`);
  console.log(`Target: ${scenario.lat}, ${scenario.lon}`);
  console.log(`API: ${API_BASE}`);
  console.log('');

  do {
    for (const pm25 of scenario.sequence) {
      const reading = await postReading(scenario, pm25);
      console.log(`[${new Date().toLocaleTimeString()}] PM2.5 ${pm25} -> reading ${reading.id}`);
      await sleep(delayMs);
    }
  } while (loop);
}

run().catch((error) => {
  console.error(`Demo sensor failed: ${error.message}`);
  process.exitCode = 1;
});
