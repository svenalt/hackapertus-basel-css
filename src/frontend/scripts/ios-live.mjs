#!/usr/bin/env node
// Watches the Angular sources and the native iOS project. On every change it builds the
// Angular app, copies it into the iOS project (cap sync), builds the iOS app with
// xcodebuild, and reinstalls and restarts it in the iOS simulator.
//
// Usage: npm run ios:live
// Pick a simulator with IOS_SIMULATOR (a name such as "iPhone 17 Pro", or a UDID).
// Without it, the script uses the booted iPhone simulator, else boots the first one there is.

import { spawn, execFileSync } from 'node:child_process';
import { watch, existsSync, statSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const iosApp = join(root, 'ios', 'App');
const derivedData = join(root, 'ios', 'DerivedData'); // ignored by ios/.gitignore
const appBundle = join(derivedData, 'Build', 'Products', 'Debug-iphonesimulator', 'App.app');

// What to watch, relative to src/frontend.
const watched = ['src', 'public', 'angular.json', 'capacitor.config.ts', 'ios/App/App'];
// Files that the build itself writes: changes there must not start another build.
const ignored = ['ios/App/App/public', 'ios/App/App/capacitor.config.json', 'ios/App/App/config.xml'];

const log = (msg) => console.log(`\x1b[36m[ios-live ${new Date().toLocaleTimeString()}]\x1b[0m ${msg}`);

function run(cmd, args, cwd = root) {
  return new Promise((resolve, reject) => {
    const child = spawn(cmd, args, { cwd, stdio: 'inherit' });
    child.on('error', reject);
    child.on('exit', (code) => (code === 0 ? resolve() : reject(new Error(`${cmd} ${args[0]} failed (exit ${code})`))));
  });
}

function simctl(...args) {
  return execFileSync('xcrun', ['simctl', ...args], { encoding: 'utf8' });
}

function pickSimulator() {
  const { devices } = JSON.parse(simctl('list', 'devices', 'available', '--json'));
  const all = Object.entries(devices)
    .filter(([runtime]) => runtime.includes('iOS'))
    .flatMap(([, list]) => list);
  const wanted = process.env.IOS_SIMULATOR;
  const device = wanted
    ? all.find((d) => d.udid === wanted || (d.name === wanted && d.state === 'Booted')) ??
      all.find((d) => d.name === wanted)
    : all.find((d) => d.state === 'Booted' && d.name.startsWith('iPhone')) ??
      all.find((d) => d.name.startsWith('iPhone'));
  if (!device) throw new Error(wanted ? `No simulator "${wanted}"` : 'No iPhone simulator installed');
  if (device.state !== 'Booted') {
    log(`Booting ${device.name}…`);
    simctl('boot', device.udid);
  }
  // Show the simulator window, if this Mac has Simulator.app (it is optional).
  try {
    execFileSync('open', ['-a', 'Simulator'], { stdio: 'ignore' });
  } catch {
    log('No Simulator window to open; the app still runs in the booted simulator.');
  }
  return device;
}

const device = pickSimulator();
log(`Simulator: ${device.name} (${device.udid})`);

async function rebuild() {
  const start = Date.now();
  log('Building Angular…');
  await run('npx', ['ng', 'build', '--configuration', 'development']);
  log('Copying into the iOS project…');
  await run('npx', ['cap', 'sync', 'ios']);
  log('Building the iOS app…');
  await run('xcodebuild', [
    '-project', 'App.xcodeproj',
    '-scheme', 'App',
    '-configuration', 'Debug',
    '-destination', `id=${device.udid}`,
    '-derivedDataPath', derivedData,
    '-quiet',
    'build',
  ], iosApp);
  const bundleId = execFileSync('plutil', ['-extract', 'CFBundleIdentifier', 'raw', join(appBundle, 'Info.plist')], { encoding: 'utf8' }).trim();
  log('Restarting the app…');
  try { simctl('terminate', device.udid, bundleId); } catch { /* not running */ }
  simctl('install', device.udid, appBundle);
  simctl('launch', device.udid, bundleId);
  log(`\x1b[32mDone in ${((Date.now() - start) / 1000).toFixed(1)} s.\x1b[0m Watching for changes…`);
}

// One build at a time; changes during a build start one more build after it.
let building = false;
let pending = false;
let timer;

async function trigger() {
  if (building) { pending = true; return; }
  building = true;
  do {
    pending = false;
    try { await rebuild(); } catch (err) { log(`\x1b[31m${err.message}\x1b[0m Waiting for the next change…`); }
  } while (pending);
  building = false;
}

// macOS also reports a file as changed when a tool only reads it (cap sync and xcodebuild
// read capacitor.config.ts on every build). Only a new modification time counts.
const startedAt = Date.now();
const lastModified = new Map();

function isRealChange(file) {
  let mtime;
  try { mtime = statSync(file).mtimeMs; } catch { return true; } // deleted or renamed
  const seen = lastModified.get(file) ?? startedAt;
  lastModified.set(file, Math.max(seen, mtime));
  return mtime > seen;
}

function onChange(file) {
  const rel = relative(root, file).split(sep).join('/');
  if (ignored.some((p) => rel === p || rel.startsWith(p + '/')) || rel.endsWith('.DS_Store')) return;
  if (!isRealChange(file)) return;
  clearTimeout(timer);
  timer = setTimeout(() => { log(`Changed: ${rel}`); trigger(); }, 400);
}

for (const target of watched) {
  const path = join(root, target);
  if (!existsSync(path)) continue;
  const isDir = statSync(path).isDirectory();
  watch(path, { recursive: isDir }, (_event, name) => onChange(isDir && name ? join(path, name) : path));
}

trigger();
