// Turns the page deck.html into the pitch deck: Chrome takes a picture of every slide and
// prints the pictures, a slide per page.
//
// The pages of the PDF are pictures on purpose. Printed directly, the soft shadows of the
// cards become pictures of their own, and the PDF view of macOS (Preview, Quick Look) draws
// them as grey boxes around every card.
//
// It also writes the deck as one page to present from: deck.html with the words, the fonts,
// the pictures and the recordings of the app in it, so the file opens in any browser by
// itself and can be sent.
//
//   node render.mjs            ../pitch_deck_en.pdf, ../pitch_deck_en.html, build/slide-01.png …
//                              and build/notes.pdf
//   node render.mjs check      only the checks and the pictures in build/, no PDF and no page
//
// It stops when the page has an error, a font is missing, a character is not in the font or
// something reaches over the edge of a slide, and it prints how many words each slide carries next to its headline.
// Chrome is taken from CHROME_PATH, else from its usual place on a Mac.
import { mkdir, readFile, stat, writeFile } from 'node:fs/promises';
import { dirname, extname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import puppeteer from 'puppeteer-core';

const HERE = dirname(fileURLToPath(import.meta.url));
const BUILD = join(HERE, 'build');
const PDF = join(HERE, '..', 'pitch_deck_en.pdf');
const PAGE = join(HERE, '..', 'pitch_deck_en.html');
const TYPES = { '.woff2': 'font/woff2', '.png': 'image/png', '.jpg': 'image/jpeg', '.mp4': 'video/mp4' };
const CHROME = process.env.CHROME_PATH ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
/** Words next to the headline that a slide may carry; labels of a chart do not count. */
const MOST_WORDS = 25;
const onlyCheck = process.argv[2] === 'check';

/** deck.html as one file: content.js, the fonts and the given pictures and recordings are written into it. */
async function single(files) {
  const inline = async (file) => {
    const bytes = await readFile(join(HERE, file)).catch(() => {
      throw new Error(`${file} is missing. The pictures and recordings of the app are made by: node clips.mjs`);
    });
    return `data:${TYPES[extname(file)]};base64,${bytes.toString('base64')}`;
  };
  let html = await readFile(join(HERE, 'deck.html'), 'utf8');
  for (const font of new Set([...html.matchAll(/url\((fonts\/[^)]+)\)/g)].map((match) => match[1]))) {
    html = html.replaceAll(`url(${font})`, `url(${await inline(font)})`);
  }
  const assets = {};
  for (const file of files) assets[file] = await inline(file);
  const words = '<script src="content.js"></script>';
  if (!html.includes(words)) throw new Error('deck.html does not load content.js as expected.');
  const content = await readFile(join(HERE, 'content.js'), 'utf8');
  const note = '<!-- Written by docs/deck/render.mjs from deck.html and content.js. Change those, not this file. -->';
  return html
    .replace('<!doctype html>', () => `<!doctype html>\n${note}`)
    .replace(words, () => `<script>window.ASSETS = ${JSON.stringify(assets)};</script>\n    <script>\n${content}    </script>`);
}

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: true,
  args: ['--hide-scrollbars', '--allow-file-access-from-files'],
  // Twice the size of a slide, so the pictures stay sharp on a large screen.
  defaultViewport: { width: 1920, height: 1080, deviceScaleFactor: 2 },
});
try {
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => message.type() === 'error' && errors.push(message.text()));
  page.on('requestfailed', (request) => errors.push(`Cannot load ${request.url()}`));
  const open = async (mode) => {
    await page.goto(pathToFileURL(join(HERE, 'deck.html')).href + `?${mode}`, { waitUntil: 'load' });
    await page.waitForFunction(() => window.__ready === true, { timeout: 15000 });
  };

  await open('print');
  const slides = await page.evaluate(() => {
    const words = (text) => text.split(/\s+/).filter((word) => /[\p{L}\p{N}]/u.test(word)).length;
    return [...document.querySelectorAll('.slide')].map((slide) => {
      const box = slide.getBoundingClientRect();
      // Something reaches over the edge of the slide, or a text is wider than its place.
      const over = [...slide.querySelectorAll('*')]
        .filter((element) => {
          const r = element.getBoundingClientRect();
          if (!r.width || !r.height) return false;
          const outside = r.left < box.left - 1 || r.right > box.right + 1 || r.top < box.top - 1 || r.bottom > box.bottom + 1;
          return outside || element.scrollWidth > element.clientWidth + 1;
        })
        .map((element) => `${element.tagName.toLowerCase()}.${element.className} “${element.textContent.trim().slice(0, 40)}”`);
      // A character the font does not have would be drawn in another font.
      const foreign = [...new Set(slide.innerText.match(/[^\u0000-\u02FF\u2000-\u206F\u20A0-\u20C4\u2122\u2212]/gu) ?? [])];
      const counted = slide.cloneNode(true);
      counted.querySelectorAll('[data-nocount]').forEach((element) => element.remove());
      return {
        headline: slide.querySelector('.headline, h1').innerText.replace(/\s+/g, ' '),
        words: words(counted.textContent.replace(/</g, ' <')),
        top: box.top + scrollY,
        over,
        foreign,
      };
    });
  });
  const fonts = await page.evaluate(() => ({
    light: document.fonts.check('300 30px "Nunito Sans"'),
    loaded: [...document.fonts].filter((font) => font.status === 'loaded').length,
  }));
  if (!fonts.light || !fonts.loaded) errors.push('The font Nunito Sans is not loaded (fonts/).');
  slides.forEach((slide, i) => slide.over.forEach((what) => errors.push(`Slide ${i + 1}: over the edge: ${what}`)));
  slides.forEach((slide, i) => slide.foreign.length && errors.push(`Slide ${i + 1}: not in the font: ${slide.foreign.join(' ')}`));
  if (errors.length) throw new Error('The deck does not render:\n  ' + errors.join('\n  '));

  await mkdir(BUILD, { recursive: true });
  const pictures = [];
  for (const [i, slide] of slides.entries()) {
    const file = join(BUILD, `slide-${String(i + 1).padStart(2, '0')}.png`);
    pictures.push(await page.screenshot({ type: 'png', clip: { x: 0, y: slide.top, width: 1920, height: 1080 } }));
    await writeFile(file, pictures.at(-1));
    const many = slide.words > MOST_WORDS ? `  <- more than ${MOST_WORDS}` : '';
    console.log(`${String(i + 1).padStart(2)}  ${String(slide.words).padStart(3)} words  ${slide.headline}${many}`);
  }
  if (!onlyCheck) {
    const sheets = await browser.newPage();
    await sheets.setContent(
      '<style>@page { size: 1920px 1080px; margin: 0 } body { margin: 0 } img { display: block; width: 1920px; height: 1080px; break-after: page }</style>' +
        pictures.map((picture) => `<img src="data:image/png;base64,${Buffer.from(picture).toString('base64')}" />`).join(''),
    );
    await sheets.evaluate(() => Promise.all([...document.images].map((image) => image.decode())));
    await sheets.pdf({ path: PDF, width: '1920px', height: '1080px', printBackground: true });
    await sheets.close();
    console.log(`${PDF}: ${slides.length} slides`);

    // The page to present from, and a walk through it: nothing is loaded from elsewhere,
    // every recording plays and every slide comes.
    const files = await page.evaluate(() => window.DECK.slides.flatMap((slide) => [slide.image?.src, ...(slide.clips ?? [])]).filter(Boolean));
    await writeFile(PAGE, await single(files));
    const show = await browser.newPage();
    await show.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 });
    const wrong = [];
    show.on('pageerror', (error) => wrong.push(error.message));
    show.on('console', (message) => message.type() === 'error' && wrong.push(message.text()));
    show.on('request', (request) => /^(data|blob):/.test(request.url()) || request.url() === pathToFileURL(PAGE).href || wrong.push(`It loads ${request.url()}`));
    await show.goto(pathToFileURL(PAGE).href, { waitUntil: 'load' });
    await show.waitForFunction(() => window.__ready === true, { timeout: 30000 });
    const videos = await show.evaluate(() => [...document.querySelectorAll('video')].map((video) => ({ clip: video.dataset.clip, ok: video.readyState >= 2 && !video.error, seconds: video.duration })));
    videos.filter((video) => !video.ok).forEach((video) => wrong.push(`The recording ${video.clip} does not play`));
    if (videos.length !== files.filter((file) => file.endsWith('.mp4')).length) wrong.push('Not every recording is on a phone');
    for (let n = 1; n <= slides.length; n += 1) {
      const current = await show.evaluate(() => [...document.querySelectorAll('.slide.current')].map((slide) => slide.id));
      if (current.join() !== `slide-${n}`) wrong.push(`After ${n - 1} steps the page shows ${current.join() || 'no slide'}`);
      await show.keyboard.press('ArrowRight');
    }
    await show.close();
    if (wrong.length) throw new Error('The page to present from does not work:\n  ' + wrong.join('\n  '));
    const seconds = videos.reduce((sum, video) => sum + video.seconds, 0);
    console.log(`${PAGE}: ${((await stat(PAGE)).size / 1e6).toFixed(1)} MB, ${videos.length} recordings of the app (${Math.round(seconds)} s)`);
    await open('notes');
    const notes = join(BUILD, 'notes.pdf');
    await page.pdf({ path: notes, format: 'A4', landscape: true, printBackground: true, preferCSSPageSize: false });
    console.log(notes);
  }
} finally {
  await browser.close();
}
