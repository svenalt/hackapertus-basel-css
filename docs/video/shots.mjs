// Records the real app for the demo video: a script uses it like a customer, in Chrome at
// phone size, against the running backend. Nothing is mocked: the answers are the backend's,
// and the voice that reads them is the app's own (the text-to-speech service).
//
//   node shots.mjs               every take
//   node shots.mjs call          one take (call, account, photo)
//
// Needs the app at APP_URL (default http://localhost:4200, see src/frontend/README.md), the
// backend with speech-to-text behind it, the text-to-speech service, and the customer's
// lines from voice.mjs (build/audio/): they are played to the app as its microphone.
// The takes account and photo log in as the local user of build/lea/ (see README.md).
// Chrome is taken from CHROME_PATH, else from its usual place on a Mac.
//
// A take is written to build/takes/<name>/: the pictures of the screen (frames/), its sound
// (sound.wav: what the customer said and what the app played, at the second it happened),
// and take.json with the time of each picture, of each tap (marks) and the backend's answers.
// It is recorded in build/recording/<name>/ and only takes the place of the earlier take
// when the backend answered every question.
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdir, readFile, rename, rm, writeFile, copyFile } from 'node:fs/promises';
import { basename, dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import ffmpeg from 'ffmpeg-static';
import puppeteer from 'puppeteer-core';
import { level, readWav, writeWav } from './voice.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const BUILD = join(HERE, 'build');
const APP_URL = process.env.APP_URL ?? 'http://localhost:4200';
const CHROME = process.env.CHROME_PATH ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const SCREEN = { width: 390, height: 844 };
const RATE = 24000; // of the sound of a take, as the spoken lines of voice.mjs

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
const now = () => Date.now() / 1000;

/** Runs in the page before the app: the microphone, a record of what the app plays, a copy of the answers. */
function prepare(lines) {
  const clock = () => Date.now() / 1000;

  // The microphone: silence, and the customer's lines when the script says them. Each
  // opening gets its own stream, because the app ends the stream it was given.
  let context;
  let bus;
  const audio = () => {
    if (!context) {
      context = new AudioContext();
      bus = context.createGain();
    }
    return context;
  };
  window.__opened = 0;
  window.__mic = [];
  navigator.mediaDevices.getUserMedia = async () => {
    const out = audio().createMediaStreamDestination();
    bus.connect(out);
    await context.resume();
    window.__opened += 1;
    return out.stream;
  };
  window.__say = async (id) => {
    const bytes = Uint8Array.from(atob(lines[id]), (c) => c.charCodeAt(0));
    const buffer = await audio().decodeAudioData(bytes.buffer);
    await context.resume();
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(bus);
    source.start(context.currentTime + 0.1);
    window.__mic.push({ id, t: clock() + 0.1, seconds: buffer.duration });
    return buffer.duration;
  };

  // What the app plays: the voice of Salus arrives as a file and is played by an audio element.
  window.__plays = [];
  const files = new Map();
  const createUrl = URL.createObjectURL.bind(URL);
  URL.createObjectURL = (object) => {
    const url = createUrl(object);
    if (object instanceof Blob) files.set(url, object);
    return url;
  };
  const watched = new WeakSet();
  const play = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function (...args) {
    if (!watched.has(this)) {
      watched.add(this);
      let playing = null;
      const stop = () => {
        if (playing) playing.end = clock();
        playing = null;
      };
      this.addEventListener('playing', () => {
        stop();
        playing = { url: this.currentSrc, t: clock(), from: this.currentTime };
        window.__plays.push(playing);
      });
      for (const event of ['pause', 'ended', 'emptied']) this.addEventListener(event, stop);
    }
    return play.apply(this, args);
  };
  window.__played = async () => {
    const played = [];
    for (const one of window.__plays) {
      const file = files.get(one.url);
      if (!file) continue;
      const bytes = new Uint8Array(await file.arrayBuffer());
      let text = '';
      for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
      played.push({ t: one.t, end: one.end ?? null, from: one.from, data: btoa(text) });
    }
    return played;
  };

  // A copy of every answer of the backend, as it arrived.
  window.__asks = [];
  const send = window.fetch;
  window.fetch = async (...args) => {
    const sent = clock();
    const response = await send(...args);
    const url = typeof args[0] === 'string' ? args[0] : args[0].url;
    if (url.includes('/ask')) {
      const ask = { sent, body: '' };
      window.__asks.push(ask);
      response
        .clone()
        .text()
        .then((body) => Object.assign(ask, { body, done: clock() }))
        .catch(() => {});
    }
    return response;
  };
}

/** Any sound file as samples of RATE, mono, 16 bit. */
function samples(bytes) {
  const made = spawnSync(
    ffmpeg,
    ['-loglevel', 'error', '-i', 'pipe:0', '-f', 's16le', '-ar', String(RATE), '-ac', '1', 'pipe:1'],
    { input: bytes, maxBuffer: 1 << 28 },
  );
  if (made.status !== 0) throw new Error(`ffmpeg cannot read a sound the app played: ${made.stderr}`);
  return made.stdout;
}

/**
 * The sound of a take from its first picture (`start`) on: the customer's lines at the
 * seconds they went into the microphone, and what the app played, each at the loudness of
 * the spoken lines. Gives the file and when the app spoke.
 */
async function sound(start, length, mic, played, files) {
  const track = new Float32Array(Math.ceil(length * RATE));
  const add = (data, at, most = Infinity) => {
    const first = Math.round((at - start) * RATE);
    const count = Math.min(data.length / 2, Math.round(most * RATE));
    for (let i = 0; i < count; i++) {
      const to = first + i;
      if (to >= 0 && to < track.length) track[to] += data.readInt16LE(i * 2);
    }
    return count / RATE;
  };
  for (const line of mic) add(readWav(await readFile(files[line.id])).data, line.t);
  const speech = [];
  for (const one of played) {
    const whole = samples(Buffer.from(one.data, 'base64'));
    if (whole.length / 2 / RATE < 0.3) continue; // the silent file that unlocks audio
    const { data } = level({ channels: 1, rate: RATE, bits: 16, data: whole });
    const from = data.subarray(Math.round(one.from * RATE) * 2);
    const seconds = add(from, one.t, one.end === null ? Infinity : one.end - one.t);
    speech.push({ t: one.t, seconds: Number(seconds.toFixed(3)) });
  }
  const data = Buffer.alloc(track.length * 2);
  track.forEach((sample, i) => data.writeInt16LE(Math.max(-32768, Math.min(32767, Math.round(sample))), i * 2));
  return { file: writeWav({ channels: 1, rate: RATE, bits: 16, data }), speech };
}

/** One browser with the app open at `path`, recording until `finish()`. */
async function session(name, path, config) {
  const dir = join(BUILD, 'recording', name);
  const kept = join(BUILD, 'takes', name);
  await rm(dir, { recursive: true, force: true });
  await mkdir(join(dir, 'frames'), { recursive: true });

  const browser = await puppeteer.launch({
    executablePath: CHROME,
    headless: true,
    // The scale factor as a flag, not only as emulation: the recorded pictures are then twice the size too.
    args: [
      '--use-fake-ui-for-media-stream',
      '--autoplay-policy=no-user-gesture-required',
      '--hide-scrollbars',
      '--force-device-scale-factor=2',
    ],
    defaultViewport: { ...SCREEN, deviceScaleFactor: 2, isMobile: true, hasTouch: true },
  });
  const page = await browser.newPage();
  const cdp = await page.createCDPSession();
  await browser.defaultBrowserContext().overridePermissions(APP_URL, ['microphone']);
  // The app follows the device language: English.
  await cdp.send('Emulation.setUserAgentOverride', {
    userAgent: await browser.userAgent(),
    acceptLanguage: 'en-US,en',
  });
  const lines = {};
  for (const [id, file] of Object.entries(config.lines)) lines[id] = (await readFile(file)).toString('base64');
  await page.evaluateOnNewDocument(prepare, lines);

  const frames = [];
  const marks = [];
  const writes = [];
  // What went wrong in the page, to say it when a take fails.
  const problems = [];
  page.on('pageerror', (error) => problems.push(`error: ${error.message}`));
  page.on('console', (message) => message.type() === 'error' && problems.push(`console: ${message.text()}`));
  page.on('requestfailed', (request) => problems.push(`failed: ${request.url()} ${request.failure()?.errorText}`));
  page.on('response', async (response) => {
    if (response.status() < 400) return;
    const body = await response.text().catch(() => '');
    problems.push(`${response.status()}: ${response.url()} ${body.slice(0, 300)}`);
  });
  cdp.on('Page.screencastFrame', (frame) => {
    const file = `frames/${String(frames.length + 1).padStart(5, '0')}.png`;
    frames.push({ t: frame.metadata.timestamp, file });
    writes.push(writeFile(join(dir, file), Buffer.from(frame.data, 'base64')));
    cdp.send('Page.screencastFrameAck', { sessionId: frame.sessionId }).catch(() => {});
  });

  await page.goto(APP_URL + path, { waitUntil: 'networkidle2' });
  await page.evaluate(() => document.fonts.ready);
  await sleep(600);
  await cdp.send('Page.startScreencast', { format: 'png', everyNthFrame: 1 });
  await sleep(300);

  const mark = (what, more = {}) => marks.push({ what, t: now(), ...more });
  const box = async (selector) => {
    const element = await page.waitForSelector(selector, { visible: true, timeout: 20000 });
    const b = await element.boundingBox();
    return { x: b.x + b.width / 2, y: b.y + b.height / 2, rect: [b.x, b.y, b.width, b.height] };
  };
  /** The customer says line `id`; resolves when it has been said. */
  const say = async (id) => {
    const seconds = await page.evaluate((id) => window.__say(id), id);
    mark('say', { id, seconds });
    await sleep(seconds * 1000 + 100);
  };
  let written = 0;

  const s = {
    page,
    sleep,
    mark,
    /** A tap with the finger on what `selector` finds. */
    async tap(selector, what) {
      const { x, y } = await box(selector);
      mark('tap', { name: what, x, y });
      await sleep(120);
      await page.touchscreen.tap(x, y);
    },
    /** The finger holds the microphone while the customer says line `id`. */
    async hold(selector, id, what) {
      const { x, y } = await box(selector);
      const opened = await page.evaluate(() => window.__opened);
      mark('down', { name: what, x, y });
      await sleep(120);
      await page.touchscreen.touchStart(x, y);
      await page.waitForFunction((opened) => window.__opened > opened, { timeout: 10000 }, opened);
      await sleep(400);
      await say(id);
      await sleep(700);
      await page.touchscreen.touchEnd();
      mark('up', { name: what, x, y });
    },
    /**
     * Taps the menu entry `selector` and gives the file input `input` the file at `path`, as if
     * chosen there. The file is handed over as data: Chrome sometimes refuses to read a file
     * that the script only names (ERR_ACCESS_DENIED on the upload).
     */
    async choose(selector, what, input, path, type) {
      const [chooser] = await Promise.all([page.waitForFileChooser(), s.tap(selector, what)]);
      await chooser.cancel();
      const data = (await readFile(path)).toString('base64');
      await page.evaluate(
        (input, data, name, type) => {
          const bytes = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
          const files = new DataTransfer();
          files.items.add(new File([bytes], name, { type }));
          const element = document.querySelector(input);
          element.files = files.files;
          element.dispatchEvent(new Event('change', { bubbles: true }));
        },
        input,
        data,
        basename(path),
        type,
      );
    },
    /** Waits until the bar of the conversation shows `state` (listening, thinking, botSpeaking ...). */
    async callState(state, timeout = 120000) {
      await page.waitForSelector(`app-call-bar button.mic.${state}`, { timeout });
    },
    /** One turn of the conversation: the customer says line `id`, Salus answers out loud. */
    async turn(id) {
      await say(id);
      const parts = await s.answer();
      await s.callState('listening');
      mark('spoken', { n: written });
      return parts;
    },
    /** Types `text` into the field that has the focus, letter by letter. */
    async type(text, what = 'type') {
      mark(what, { text });
      for (const letter of text) {
        await page.keyboard.type(letter);
        await sleep(letter === ' ' ? 55 : 38);
      }
      mark('typed');
    },
    /** Waits until the next answer stands in the chat in full, and notes where its parts are. */
    async answer() {
      written += 1;
      const n = written;
      await page.waitForFunction(
        (n) =>
          document.querySelectorAll('.ai .bubble.bot.working').length > 0 ||
          document.querySelectorAll('.ai .bubble.bot').length >= n,
        { timeout: 30000 },
        n,
      );
      mark('working', { n });
      await page.waitForFunction(
        (n) => document.querySelectorAll('.ai .bubble.bot:not(.working)').length >= n,
        { timeout: 120000 },
        n,
      );
      mark('writing', { n });
      await page.waitForFunction(
        (n) => document.querySelectorAll('.ai .ka-read-aloud').length >= n,
        { timeout: 120000 },
        n,
      );
      await sleep(700);
      const parts = await page.evaluate(() => {
        const rect = (el) => {
          if (!el) return null;
          const r = el.getBoundingClientRect();
          return [r.x, r.y, r.width, r.height];
        };
        const turn = [...document.querySelectorAll('.ai')].at(-1);
        return {
          bubble: rect(turn.querySelector('.bubble.bot')),
          notes: rect(turn.querySelector('.ka-notes')),
          note: rect(turn.querySelector('.ka-note.uncertainty')),
          sources: rect(turn.querySelector('.sources')),
          hotline: rect(turn.querySelector('.hotline')),
        };
      });
      mark('written', { n, ...parts });
      return parts;
    },
    async finish() {
      await sleep(1200);
      await cdp.send('Page.stopScreencast');
      await Promise.all(writes);
      const page_ = await page.evaluate(async () => ({
        mic: window.__mic,
        asks: window.__asks,
        played: await window.__played(),
      }));
      const answers = page_.asks.map((ask) => {
        const events = ask.body
          .split('\n')
          .filter(Boolean)
          .map((line) => JSON.parse(line));
        const last =
          events.findLast((event) => event.answer || event.event === 'answer' || event.type === 'answer') ??
          events.at(-1);
        return {
          sent: ask.sent,
          done: ask.done,
          seconds: Number((ask.done - ask.sent).toFixed(2)),
          events: events.length,
          last,
        };
      });
      await browser.close();
      const start = frames[0].t;
      const span = frames.at(-1).t - start;
      const heard = await sound(start, span + 1, page_.mic, page_.played, config.lines);
      await writeFile(join(dir, 'sound.wav'), heard.file);
      const take = { name, screen: SCREEN, start, mic: page_.mic, speech: heard.speech, frames, marks, answers };
      await writeFile(join(dir, 'take.json'), JSON.stringify(take) + '\n');
      // A still of each finished answer, to look at.
      for (const m of marks.filter((m) => m.what === 'written')) {
        const frame = frames.findLast((f) => f.t <= m.t) ?? frames.at(-1);
        await copyFile(join(dir, frame.file), join(dir, `answer-${m.n}.png`));
      }
      const failed = answers.find((answer) => !answer.last?.response);
      if (failed || answers.length < written)
        throw new Error(
          `take ${name}: the backend gave no answer: ${JSON.stringify(failed?.last ?? null).slice(0, 400)}\n` +
            problems.map((problem) => `  ${problem}\n`).join('') +
            `The earlier take is kept. What was recorded is in ${dir}`,
        );
      await rm(kept, { recursive: true, force: true });
      await mkdir(dirname(kept), { recursive: true });
      await rename(dir, kept);
      console.log(`${name}: ${frames.length} pictures in ${span.toFixed(1)} s, Salus spoke ${heard.speech.length} times`);
      for (const [i, answer] of answers.entries()) {
        const { type, guardrails, text } = answer.last.response.answer;
        console.log(`  answer ${i + 1} after ${answer.seconds} s (${type}; ${guardrails.join(', ') || 'no check stepped in'}): ${text}`);
      }
      return take;
    },
  };
  return s;
}

const MIC = 'button.big-mic';
const ATTACH = 'button.attach-review';
const FIELD = '#ka-draft';
const SEND = 'button.send';

/** Logs in on the login page with the local user of build/lea/. */
async function login(s, user) {
  await s.tap('input[formControlName="insuranceNumber"]', 'number');
  await s.type(user.insurance_number, 'login');
  await s.tap('input[formControlName="password"]', 'password');
  await s.type(user.password, 'login');
  await s.sleep(300);
  await s.tap('button.primary[type=submit]', 'log-in');
  await s.page.waitForSelector('a.primary[routerLink="/assistent"]', { visible: true });
  s.mark('account');
}

const TAKES = {
  /** Open the assistant from the help button and talk to it: five questions, answered out loud. */
  async call(config) {
    const s = await session('call', '/', config);
    await s.sleep(1500);
    await s.tap('button.help', 'help');
    await s.sleep(1900);
    await s.tap('app-help-sheet button.row', 'assistant');
    await s.page.waitForSelector(MIC, { visible: true });
    s.mark('chat');
    await s.sleep(1800);
    await s.tap('button.call-dock', 'call');
    await s.callState('listening');
    s.mark('listening');
    await s.sleep(900);
    for (const id of config.call) {
      await s.turn(id);
      await s.sleep(700);
    }
    await s.tap('app-call-bar button.hang-up', 'hang-up');
    await s.sleep(1500);
    return s.finish();
  },
  /** Logged in: the statement CSS sent is in "My documents"; a typed question about it. */
  async account(config) {
    const s = await session('account', '/login', config);
    await s.sleep(800);
    await login(s, config.user);
    await s.sleep(1800);
    await s.tap('section.card a.row.nav', 'documents');
    await s.page.waitForSelector('ul.list.documents', { visible: true });
    s.mark('documents');
    await s.sleep(1800);
    await s.tap('a.ka-pill.ask', 'ask');
    // A chat about a document opens with the text row: the person asks about it in writing.
    await s.page.waitForSelector(FIELD, { visible: true });
    await s.page.waitForSelector('.pending-files .file-chip', { visible: true });
    s.mark('chat');
    await s.sleep(1000);
    await s.tap(FIELD, 'field');
    await s.sleep(400);
    await s.type(config.typed.account[0]);
    await s.sleep(450);
    await s.tap(SEND, 'send');
    await s.answer();
    await s.sleep(3000);
    return s.finish();
  },
  /** Logged in: a new chat has the stored statement attached; a spoken question, and a photo of a new bill with it. */
  async photo(config) {
    const s = await session('photo', '/login', config);
    // The page shows the photo next to the phone.
    await copyFile(config.user.photo, join(BUILD, 'recording/photo/photo.jpg'));
    await s.sleep(800);
    await login(s, config.user);
    await s.sleep(1200);
    await s.tap('a.primary[routerLink="/assistent"]', 'new-chat');
    await s.page.waitForSelector(MIC, { visible: true });
    await s.page.waitForSelector('.pending-files .file-chip', { visible: true });
    s.mark('chat');
    await s.sleep(2800);
    await s.hold(MIC, 'another', 'mic');
    // A file is added to a recording before it is sent: the button is there once she has spoken.
    await s.page.waitForSelector(ATTACH, { visible: true });
    await s.sleep(900);
    await s.tap(ATTACH, 'file');
    await s.sleep(900);
    await s.choose(
      '.ka-menu button[mat-menu-item]:nth-of-type(2)',
      'take-photo',
      'input[type=file][capture]',
      config.user.photo,
      'image/jpeg',
    );
    s.mark('photo-chosen');
    await s.sleep(1800);
    await s.tap('button.big-mic.is-send', 'send-voice');
    await s.answer();
    await s.sleep(3000);
    return s.finish();
  },
};

const narration = JSON.parse(await readFile(join(HERE, 'narration.json'), 'utf8'));
const timing = JSON.parse(await readFile(join(BUILD, 'timing.json'), 'utf8'));
const spoken = Object.values(timing.scenes)
  .flat()
  .filter((line) => line.who === 'customer');
const userFile = join(BUILD, 'lea/user.json');
const config = {
  typed: Object.fromEntries(narration.scenes.map((scene) => [scene.id, scene.typed ?? []])),
  /** The customer's lines: id -> file. */
  lines: Object.fromEntries(spoken.map((line) => [line.id, join(BUILD, line.file)])),
  /** The lines of the conversation, in the order of narration.json. */
  call: spoken.filter((line) => line.id !== 'another').map((line) => line.id),
  /** The local user: insurance_number, password, photo (the path of the photo of a bill). */
  user: existsSync(userFile) ? JSON.parse(await readFile(userFile, 'utf8')) : null,
};
const wanted = process.argv.slice(2);
for (const name of wanted.length ? wanted : Object.keys(TAKES)) {
  if (!TAKES[name]) throw new Error(`no take called ${name}`);
  if (name !== 'call' && !config.user) throw new Error(`take ${name} needs the local user: ${userFile} is missing (README.md)`);
  await TAKES[name](config);
}
