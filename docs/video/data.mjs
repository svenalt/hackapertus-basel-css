// Puts what the page demo_video.html needs into one file it can load from disk: the lengths
// of the spoken lines (build/timing.json) and, for each take of shots.mjs, the times of its
// pictures, taps and spoken sentences and the answers of the backend
// (build/takes/<name>/take.json, sound.wav).
//
//   node data.mjs      -> build/data.js
import { readdir, readFile, writeFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { readWav } from './voice.mjs';

const BUILD = join(dirname(fileURLToPath(import.meta.url)), 'build');
const round = (seconds) => Number(seconds.toFixed(3));

/**
 * The short silences inside a spoken sentence of Salus, as seconds of the take: where a cut
 * or a fade does not fall into a word. `track` is the take's sound.wav.
 */
function pauses(track, { t, seconds }) {
  const step = Math.round(track.rate * 0.02);
  const from = Math.max(0, Math.round(t * track.rate));
  const to = Math.min(track.data.length / 2, Math.round((t + seconds) * track.rate));
  const loud = [];
  for (let at = from; at + step <= to; at += step) {
    let sum = 0;
    for (let i = at; i < at + step; i++) sum += track.data.readInt16LE(i * 2) ** 2;
    loud.push(Math.sqrt(sum / step));
  }
  const quiet = 0.06 * [...loud].sort((a, b) => a - b)[Math.floor(loud.length * 0.9)];
  const found = [];
  let start = null;
  loud.forEach((value, i) => {
    if (value < quiet) start ??= i;
    else {
      // Not the silence before the first word, and at least 0.14 s long.
      if (start !== null && start > 0 && i - start >= 7) found.push(round(t + ((start + i) / 2) * 0.02));
      start = null;
    }
  });
  return found;
}

export async function writeData() {
  const timing = JSON.parse(await readFile(join(BUILD, 'timing.json'), 'utf8'));
  const takes = {};
  const dir = join(BUILD, 'takes');
  for (const name of existsSync(dir) ? await readdir(dir) : []) {
    const file = join(dir, name, 'take.json');
    if (!existsSync(file)) continue;
    const take = JSON.parse(await readFile(file, 'utf8'));
    const sound = join(dir, name, 'sound.wav');
    const track = existsSync(sound) ? readWav(await readFile(sound)) : null;
    const since = ({ t, ...rest }) => ({ ...rest, t: round(t - take.start) });
    takes[name] = {
      screen: take.screen,
      // Seconds since the first picture. Picture n is frames/<n, five digits>.png.
      frames: take.frames.map((frame) => round(frame.t - take.start)),
      // What is heard, in sound.wav from the first picture on: the customer's lines (mic)
      // and each sentence the app spoke (speech), with the silences inside it.
      sound: track ? `takes/${name}/sound.wav` : null,
      mic: take.mic.map(since),
      speech: take.speech.map(since).map((clip) => ({ ...clip, pauses: pauses(track, clip) })),
      marks: take.marks.map(since),
      answers: take.answers.map(({ last }) => {
        const { answer, transcript, document, documents, timings } = last.response;
        return {
          type: answer.type,
          text: answer.text,
          guardrails: answer.guardrails,
          topic: answer.topic,
          calculation: answer.calculation,
          next_step: answer.next_step ?? null,
          uncertainty: answer.uncertainty ?? null,
          sources: answer.sources.map(({ publisher, topic, url }) => ({ publisher, topic, url })),
          transcript: transcript?.text ?? null,
          documents: (documents ?? (document ? [document] : [])).map(({ filename, kind }) => ({ filename, kind })),
          timings,
        };
      }),
    };
  }
  await writeFile(join(BUILD, 'data.js'), `window.DATA = ${JSON.stringify({ timing, takes })};\n`);
  return { timing, takes };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const { takes } = await writeData();
  console.log('build/data.js written, takes:', Object.keys(takes).join(', ') || 'none');
}
