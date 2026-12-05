// Cuts a recording of the real app into what the phones of the deck show: a short clip
// (clips/, played when the deck is presented in a browser) and a still (img/, for the PDF).
//
//   node clips.mjs                 from ../video/build/takes/call
//   node clips.mjs <directory>     from another take of the call
//
// The take is recorded by ../video/shots.mjs (see ../video/README.md): pictures of the
// screen with their time, and the time of each tap, question and answer (marks). The clips
// are cut at these marks and have no sound. The wait for an answer is cut out: a clip shows
// how the app is used, not how long an answer takes.
// It stops when an answer is not what its slide says (the bill: CHF 370; no recommendation;
// the medical advice line; a handover), so a wrong answer of the model never gets onto a slide.
import { spawnSync } from 'node:child_process';
import { copyFile, mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import ffmpeg from 'ffmpeg-static';

const HERE = dirname(fileURLToPath(import.meta.url));
const TAKE = resolve(process.argv[2] ?? join(HERE, '../video/build/takes/call'));
/** Seconds of a clip before the customer speaks and after the answer is written. */
const BEFORE = 0.8;
const AFTER = 4;
/** Seconds of "One moment" a clip keeps between a question and its answer. */
const WAIT = 1;

const take = JSON.parse(await readFile(join(TAKE, 'take.json'), 'utf8'));
const marks = take.marks;
// The pictures are in the order the screen showed them, but the time of one can lie a few
// hundredths of a second before that of the one before it: no picture is earlier than the last.
take.frames.reduce((last, frame) => (frame.t = Math.max(frame.t, last)), 0);
const mark = (what, where = {}) => {
  const found = marks.find((m) => m.what === what && Object.entries(where).every(([key, value]) => m[key] === value));
  if (!found) throw new Error(`The take has no mark ${what} ${JSON.stringify(where)}`);
  return found.t;
};
/**
 * The n-th question of the call, as the spans of the take a clip keeps: the customer speaks,
 * then the answer is written. The wait between them is left out but for its first second.
 */
const turn = (n) => {
  const said = marks.filter((m) => m.what === 'say')[n - 1];
  if (!said) throw new Error(`The take has no question ${n}`);
  const [working, writing] = [mark('working', { n }), mark('writing', { n })];
  return {
    spans: [
      [said.t - BEFORE, Math.min(working + WAIT, writing)],
      [writing, mark('written', { n }) + AFTER],
    ],
  };
};
const response = (n) => take.answers[n - 1].last.response;
const answer = (n) => response(n).answer;

// What the answers on the slides must be. The model's answers differ between takes, and
// the app answers in the language UI_LANGUAGE sets (the deck is English).
const wrong = [];
const must = (n, what, holds) => holds || wrong.push(`Answer ${n} ${what}:\n    “${answer(n).text}”`);
// The answer follows the language the question was heard in.
for (const n of [2, 3, 4, 5]) must(n, 'is not in English', answer(n).language === 'en' && response(n).transcript.language === 'en');
for (const amount of ['370', '300', '70', '630']) {
  must(2, `does not name ${amount} francs (slide 3)`, new RegExp(`\\b${amount}\\b`).test(answer(2).text));
}
must(3, 'is not a refusal to recommend (slide 4)', answer(3).type === 'refuse');
must(4, 'does not name the medical advice line (slide 4)', /277 77 77/.test(answer(4).text));
must(5, 'is not a handover to customer service (slide 4)', answer(5).type === 'refer');
if (wrong.length) throw new Error(`This take cannot go onto the slides. Record the call again.\n  ${wrong.join('\n  ')}`);

const CLIPS = [
  // From the home screen of myCSS to the assistant that listens; the still is the empty chat.
  { name: 'app-start', spans: [[take.start, mark('listening') + 1.5]], still: mark('chat') + 1.5 },
  { name: 'app-calculation', ...turn(2) },
  { name: 'app-no-recommendation', ...turn(3) },
  // Slide 4 plays these two after the one above; its still is the one above.
  { name: 'app-medical', ...turn(4), still: null },
  { name: 'app-handover', ...turn(5), still: null },
];

await mkdir(join(HERE, 'clips'), { recursive: true });
await mkdir(join(HERE, 'img'), { recursive: true });
await mkdir(join(HERE, 'build'), { recursive: true });
/** The picture on the screen at a second of the take. */
const shown = (t) => take.frames.findLast((frame) => frame.t <= t) ?? take.frames[0];

/** The pictures of a span of the take, each with the seconds it stays: they were taken when the screen changed. */
const pictures = ([from, to]) => {
  const frames = take.frames.slice(take.frames.indexOf(shown(from))).filter((frame, i) => i === 0 || frame.t < to);
  return frames
    .map((frame, i) => ({ file: frame.file, seconds: Math.min(frames[i + 1]?.t ?? to, to) - Math.max(frame.t, from) }))
    .filter((picture) => picture.seconds > 0);
};

for (const clip of CLIPS) {
  const frames = clip.spans.flatMap(pictures);
  const list = frames.flatMap((frame) => [`file '${join(TAKE, frame.file)}'`, `duration ${frame.seconds.toFixed(4)}`]);
  // The list ends with its last picture once more, or its duration is not kept.
  list.push(`file '${join(TAKE, frames.at(-1).file)}'`);
  const listFile = join(HERE, 'build', `${clip.name}.txt`);
  await writeFile(listFile, list.join('\n') + '\n');
  const out = join(HERE, 'clips', `${clip.name}.mp4`);
  const made = spawnSync(
    ffmpeg,
    // H.264 without sound, 25 pictures a second: every browser plays it.
    ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', listFile, '-vf', 'fps=25,format=yuv420p',
      '-c:v', 'libx264', '-preset', 'slow', '-crf', '26', '-movflags', '+faststart', '-an', out],
    { encoding: 'utf8' },
  );
  if (made.status !== 0) throw new Error(`ffmpeg failed for ${clip.name}:\n${made.stderr}`);
  if (clip.still !== null) await copyFile(join(TAKE, shown(clip.still ?? clip.spans.at(-1)[1]).file), join(HERE, 'img', `${clip.name}.png`));
  console.log(`${clip.name}: ${frames.reduce((sum, frame) => sum + frame.seconds, 0).toFixed(1)} s, ${frames.length} pictures`);
}
