// Turns the page demo_video.html into the video file: Chrome draws the page second by
// second, ffmpeg joins the pictures and the sound (the narrator's lines, and the customer
// and Salus as recorded with the app).
//
//   node render.mjs                       build/demo.mp4, 30 pictures per second
//   node render.mjs --fps 10              a quick draft
//   node render.mjs --from 20 --to 35     only these seconds -> build/demo-20-35.mp4
//   node render.mjs stills 3 12.5 40      single pictures -> build/stills/
//   node render.mjs sound                 only build/narration.wav
//   node render.mjs timeline              the scenes and what is heard when
//
// Needs build/ filled by voice.mjs, shots.mjs and data.mjs. Chrome is taken from
// CHROME_PATH, else from its usual place on a Mac; ffmpeg comes with the package ffmpeg-static.
// The page's font is downloaded from Google Fonts once and kept in build/fonts/.
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { once } from 'node:events';
import { existsSync } from 'node:fs';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import ffmpeg from 'ffmpeg-static';
import puppeteer from 'puppeteer-core';
import { readWav, writeWav } from './voice.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const BUILD = join(HERE, 'build');
const CHROME = process.env.CHROME_PATH ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

const args = process.argv.slice(2);
const option = (name, fallback) => (args.includes(name) ? Number(args[args.indexOf(name) + 1]) : fallback);

/**
 * The sound of the video in one track: every line of the narrator at its second (cues), and
 * the pieces of the takes' sound, where the customer and Salus speak (clips: seconds `from`
 * to `to` of a file, heard from video second `at`, faded in and out).
 */
async function mix({ cues, clips, duration }, from, to) {
  const rate = 24000;
  const track = new Float32Array(Math.ceil((to - from) * rate));
  const files = new Map();
  const read = async (file) => {
    if (!files.has(file)) {
      const wav = readWav(await readFile(join(BUILD, file)));
      if (wav.rate !== rate || wav.channels !== 1 || wav.bits !== 16)
        throw new Error(`${file}: expected 24 kHz, mono, 16 bit`);
      files.set(file, wav);
    }
    return files.get(file);
  };
  const pieces = cues
    .map((cue) => ({ file: cue.file, at: cue.at, from: 0, to: Infinity, gain: 1, fadeIn: 0, fadeOut: 0 }))
    .concat(clips);
  for (const piece of pieces) {
    const wav = await read(piece.file);
    const first = Math.round(piece.from * rate);
    const last = Math.min(wav.data.length / 2, Math.round(piece.to * rate));
    const start = Math.round((piece.at - from) * rate);
    for (let i = first; i < last; i++) {
      const at = start + i - first;
      if (at < 0 || at >= track.length) continue;
      const fade = Math.min(
        1,
        piece.fadeIn ? (i - first) / (piece.fadeIn * rate) : 1,
        piece.fadeOut ? (last - i) / (piece.fadeOut * rate) : 1,
      );
      track[at] += wav.data.readInt16LE(i * 2) * piece.gain * fade;
    }
  }
  const data = Buffer.alloc(track.length * 2);
  track.forEach((sample, i) => data.writeInt16LE(Math.max(-32768, Math.min(32767, Math.round(sample))), i * 2));
  const file = join(BUILD, from === 0 && to === duration ? 'narration.wav' : `narration-${from}-${to}.wav`);
  await writeFile(file, writeWav({ channels: 1, rate, bits: 16, data }));
  return file;
}

/** Where a file of Google Fonts is kept after its first download. */
export const fontFile = (url) => join(BUILD, 'fonts', createHash('sha256').update(url).digest('hex').slice(0, 20));

/**
 * Answers the page's requests to Google Fonts from build/fonts/, and downloads what is not
 * there yet. So a render needs no network after the first one, and a network that answers
 * with its login page cannot put another font into the video.
 */
async function fontsFromDisk(page, errors) {
  await mkdir(join(BUILD, 'fonts'), { recursive: true });
  await page.setRequestInterception(true);
  page.on('request', async (request) => {
    const url = request.url();
    if (!/^https:\/\/fonts\.(googleapis|gstatic)\.com\//.test(url)) return request.continue();
    const file = fontFile(url);
    try {
      if (!existsSync(file)) {
        // The same browser name as the page's: Google Fonts chooses the format by it.
        const response = await fetch(url, { headers: { 'User-Agent': request.headers()['user-agent'] } });
        if (!response.ok) throw new Error(`status ${response.status}`);
        await writeFile(file, Buffer.from(await response.arrayBuffer()));
      }
      await request.respond({
        status: 200,
        contentType: url.includes('/css') ? 'text/css' : 'font/woff2',
        headers: { 'Access-Control-Allow-Origin': '*' },
        body: await readFile(file),
      });
    } catch (error) {
      errors.push(`The font is not in build/fonts/ and cannot be downloaded: ${url} (${error.cause?.code ?? error.message})`);
      await request.abort();
    }
  });
}

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: true,
  args: ['--hide-scrollbars', '--allow-file-access-from-files', '--force-device-scale-factor=1'],
  defaultViewport: { width: 1920, height: 1080, deviceScaleFactor: 1 },
});
try {
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => message.type() === 'error' && errors.push(message.text()));
  await fontsFromDisk(page, errors);
  await page.goto(pathToFileURL(join(HERE, 'demo_video.html')).href + '?render', { waitUntil: 'load' });
  await page.waitForFunction(() => window.__ready === true, { timeout: 15000 }).catch(() => {});
  if (errors.length) throw new Error('The page does not run:\n  ' + errors.join('\n  '));
  const timeline = await page.evaluate(() => window.__timeline);
  const picture = async (t) => {
    await page.evaluate((t) => window.__seek(t), t);
    return page.screenshot({ type: 'png', optimizeForSpeed: true });
  };

  if (args[0] === 'stills') {
    await mkdir(join(BUILD, 'stills'), { recursive: true });
    for (const t of args.slice(1).map(Number)) {
      const file = join(BUILD, 'stills', `t-${t.toFixed(1).padStart(5, '0')}.png`);
      await writeFile(file, await picture(t));
      console.log(file);
    }
  } else if (args[0] === 'timeline') {
    const lines = [
      ...Object.entries(timeline.scenes).map(([scene, at]) => [at, `scene ${scene}`]),
      ...timeline.cues.map((cue) => [cue.at, `  narrator ${cue.file}, ${cue.seconds} s`]),
      ...timeline.clips.map((clip) => [clip.at, `  app      ${clip.file} ${clip.from.toFixed(1)} to ${clip.to.toFixed(1)}`]),
      ...timeline.shown.map((shown) => [shown.at, `  shown    ${shown.text}`]),
    ];
    for (const [at, text] of lines.sort((a, b) => a[0] - b[0])) console.log(`${at.toFixed(1).padStart(6)} s  ${text}`);
    console.log(`${timeline.duration.toFixed(1).padStart(6)} s  end`);
  } else if (args[0] === 'sound') {

    console.log(await mix(timeline, 0, timeline.duration));
  } else {
    const fps = option('--fps', 30);
    const from = option('--from', 0);
    const to = Math.min(option('--to', timeline.duration), timeline.duration);
    const whole = from === 0 && to === timeline.duration;
    const out = join(BUILD, whole ? (fps === 30 ? 'demo.mp4' : `demo-${fps}fps.mp4`) : `demo-${from}-${to}.mp4`);
    const sound = await mix(timeline, from, to);
    const encoder = spawn(
      ffmpeg,
      ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(fps), '-c:v', 'png', '-i', '-', '-i', sound]
        .concat(['-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-r', String(fps)])
        .concat(['-c:a', 'aac', '-b:a', '160k', '-ar', '48000', '-ac', '2', '-movflags', '+faststart', out]),
      { stdio: ['pipe', 'inherit', 'inherit'] },
    );
    const frames = Math.round((to - from) * fps);
    const began = Date.now();
    for (let i = 0; i < frames; i++) {
      if (!encoder.stdin.write(await picture(from + i / fps))) await once(encoder.stdin, 'drain');
      if (i % (fps * 5) === 0)
        console.log(
          `second ${(from + i / fps).toFixed(0)} of ${to.toFixed(0)}, ${((Date.now() - began) / 1000).toFixed(0)} s so far`,
        );
    }
    encoder.stdin.end();
    const [code] = await once(encoder, 'close');
    if (code !== 0) throw new Error(`ffmpeg ended with ${code}`);
    console.log(`${out}: ${(to - from).toFixed(1)} s, ${frames} pictures`);
    for (const [scene, start] of Object.entries(timeline.scenes))
      console.log(`  ${start.toFixed(1).padStart(6)} s  ${scene}`);
  }
} finally {
  await browser.close();
}
