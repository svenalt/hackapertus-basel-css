import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { routes } from '../../app.routes';
import { I18n } from '../../i18n/i18n';
import { AssistantApi, Question, Reply } from './assistant-api';
import { fileTypeOf } from './assistant';
import { formatDuration, liveIssue, micErrorOf, recordingIssue, toBars } from './recorder';
import { SpeechApi, SpeechError } from './speech-api';

class FakeApi {
  ask = vi.fn(async (question: Question): Promise<Reply> => {
    await new Promise((resolve) => setTimeout(resolve, 30));
    return {
      transcript: 'text' in question ? question.text : 'gesprochen',
      answer: 'Eine Antwort.',
      offerHotline: false,
    };
  });
  newConversation = vi.fn();
}

class FakeSpeech {
  speak = vi.fn(async (_text: string): Promise<Blob> => new Blob(['RIFF'], { type: 'audio/wav' }));
}

/** Pretends the browser answers navigator.permissions.query for the microphone with state. */
function micPermissionIs(state: PermissionState) {
  const query = vi.fn(async () => ({ state, onchange: null }) as unknown as PermissionStatus);
  Object.defineProperty(navigator, 'permissions', { value: { query }, configurable: true });
}

/** A browser that can record; getUserMedia does what the test says. */
function canRecordWith(getUserMedia: () => Promise<MediaStream>) {
  Object.defineProperty(navigator, 'mediaDevices', {
    value: { getUserMedia: vi.fn(getUserMedia) },
    configurable: true,
  });
  vi.stubGlobal('MediaRecorder', class {});
}

const fakeStream = () => ({ getTracks: () => [{ stop: vi.fn() }] }) as unknown as MediaStream;

describe('Assistant', () => {
  let api: FakeApi;
  let speech: FakeSpeech;

  beforeEach(() => {
    api = new FakeApi();
    speech = new FakeSpeech();
    micPermissionIs('prompt');
    TestBed.configureTestingModule({
      providers: [
        provideRouter(routes),
        { provide: AssistantApi, useValue: api },
        { provide: SpeechApi, useValue: speech },
      ],
    });
    TestBed.inject(I18n).lang.set('de');
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    delete (navigator as { mediaDevices?: unknown }).mediaDevices;
  });

  async function open() {
    const harness = await RouterTestingHarness.create('/assistent');
    return { harness, el: harness.routeNativeElement as HTMLElement };
  }

  const press = (el: HTMLElement) =>
    el.querySelector('.big-mic')!.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true }));
  const leftButton = (el: HTMLElement) =>
    el.querySelectorAll<HTMLButtonElement>('.controls .control button')[0];
  const rightButton = (el: HTMLElement) =>
    el.querySelectorAll<HTMLButtonElement>('.controls .control button')[1];

  it('starts voice first: the big microphone at the bottom, typing beside it', async () => {
    const { el } = await open();
    expect(el.querySelector('h1')?.textContent).toContain('Salus');
    expect(el.querySelector('.dock .controls .big-mic')).not.toBeNull();
    expect(el.querySelector('.empty h2')?.textContent).toContain('Wie kann ich helfen?');
    expect(leftButton(el).getAttribute('aria-label')).toBe('Zur Texteingabe wechseln');
    expect(el.querySelector('#ka-draft')).toBeNull();
  });

  it('starts a new backend conversation each time the chat opens', async () => {
    await open();
    expect(api.newConversation).toHaveBeenCalledTimes(1);
  });

  it('follows the interface language', async () => {
    const { harness, el } = await open();
    TestBed.inject(I18n).lang.set('fr');
    await harness.fixture.whenStable();
    expect(el.querySelector('h1')?.textContent).toContain('Salus');
    expect(el.querySelector('.empty h2')?.textContent).toContain(
      'Comment puis-je vous aider\u00a0?',
    );

    TestBed.inject(I18n).lang.set('en');
    await harness.fixture.whenStable();
    expect(el.querySelector('.controls')?.textContent).toContain('Type');
  });

  it('shows the compact row while the field has focus, and sends a typed question', async () => {
    const { harness, el } = await open();
    leftButton(el).click();
    // Focused within the tap itself, so phones open the keyboard.
    expect(document.activeElement?.id).toBe('ka-draft');
    await harness.fixture.whenStable();
    // Focused: + · field with camera · microphone; the big microphone and its row are gone.
    expect(el.querySelector('.text-row.is-typing')).not.toBeNull();
    expect(el.querySelector('.dock .controls')).toBeNull();
    expect(el.querySelector('.dock .feedback')).toBeNull();
    expect(el.querySelector('.text-row .field-btn')).not.toBeNull();
    expect(el.querySelector('.text-row .to-voice')).not.toBeNull();

    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Was ist eine Franchise?';
    input.dispatchEvent(new Event('input'));
    await harness.fixture.whenStable();
    expect(el.querySelector('.text-row .to-voice')).toBeNull();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    await harness.fixture.whenStable();

    expect(api.ask).toHaveBeenCalledWith({ text: 'Was ist eine Franchise?' });

    // A tap in the chat closes the keyboard: the full dock is back, without the field.
    el.querySelector('.body')!.dispatchEvent(new Event('pointerdown', { bubbles: true }));
    await harness.fixture.whenStable();
    expect(el.querySelector('#ka-draft')).toBeNull();
    leftButton(el).click();
    await harness.fixture.whenStable();

    // Focus elsewhere (keyboard closed): the full dock is back, without the field.
    el.querySelector<HTMLInputElement>('#ka-draft')!.blur();
    await harness.fixture.whenStable();
    expect(el.querySelector('.dock .big-mic')).not.toBeNull();
    expect(el.querySelector('#ka-draft')).toBeNull();
    expect(leftButton(el).getAttribute('aria-label')).toBe('Zur Texteingabe wechseln');
    expect(el.querySelector('.user-text')?.textContent).toContain('Was ist eine Franchise?');
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.ai .bubble.bot p')?.textContent).toContain('Salut! Eine Antwort.');
    });
    expect(el.querySelector('.ai .avatar app-salus-glyph')).not.toBeNull();

    // Salus greets only in its first reply.
    leftButton(el).click();
    await harness.fixture.whenStable();
    const again = el.querySelector<HTMLInputElement>('#ka-draft')!;
    again.value = 'Und die Prämie?';
    again.dispatchEvent(new Event('input'));
    await harness.fixture.whenStable();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      const replies = el.querySelectorAll('.ai .bubble.bot p');
      expect(replies.length).toBe(2);
      expect(replies[1].textContent?.trim()).toMatch(/^Eine Antwort\./);
    });
  });

  it('shows a general working line while it prepares the answer, nothing understood', async () => {
    const { harness, el } = await open();
    leftButton(el).click();
    await harness.fixture.whenStable();
    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Halsweh';
    input.dispatchEvent(new Event('input'));
    harness.fixture.detectChanges();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    harness.fixture.detectChanges();
    const working = el.querySelector('.bubble.working')?.textContent ?? '';
    expect(working).toContain('Wir bearbeiten Ihre Anfrage');
    expect(working).not.toContain('Halsweh');
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.bubble.working')).toBeNull();
    });
  });

  it('vibrates when a message is sent', async () => {
    const vibrate = vi.fn();
    Object.defineProperty(navigator, 'vibrate', { value: vibrate, configurable: true });
    const { harness, el } = await open();
    leftButton(el).click();
    await harness.fixture.whenStable();
    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Hallo';
    input.dispatchEvent(new Event('input'));
    harness.fixture.detectChanges();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    expect(vibrate).toHaveBeenCalled();
    delete (navigator as { vibrate?: unknown }).vibrate;
  });

  it('explains why it needs the microphone before the browser asks', async () => {
    canRecordWith(async () => fakeStream());
    const { harness, el } = await open();
    press(el);
    await harness.fixture.whenStable();
    expect(navigator.mediaDevices.getUserMedia).not.toHaveBeenCalled();
    expect(el.querySelector('.feedback')?.textContent).toContain(
      'braucht die App Zugriff auf das Mikrofon',
    );

    el.querySelector<HTMLButtonElement>('.feedback-actions button')!.click();
    await vi.waitFor(async () => {
      await harness.fixture.whenStable();
      expect(el.querySelector('.feedback')?.textContent).toContain('Danke.');
    });
    expect(navigator.mediaDevices.getUserMedia).toHaveBeenCalledTimes(1);
  });

  it('explains how to turn the microphone back on when access is blocked', async () => {
    canRecordWith(async () => {
      throw Object.assign(new Error('denied'), { name: 'NotAllowedError' });
    });
    micPermissionIs('denied');
    const { harness, el } = await open();
    press(el);
    await harness.fixture.whenStable();
    const feedback = el.querySelector('.feedback')!;
    expect(feedback.classList).toContain('is-problem');
    expect(feedback.textContent).toContain('Das Mikrofon ist blockiert.');
    expect(feedback.textContent).toContain('Mikrofon');
    expect(feedback.textContent).toContain('neu');
    const actions = [...el.querySelectorAll('.feedback-actions button')].map((b) =>
      b.textContent?.trim(),
    );
    expect(actions).toEqual(['refresh Nochmals versuchen', 'keyboard Lieber schreiben']);

    // "Lieber schreiben": straight into the field.
    el.querySelectorAll<HTMLButtonElement>('.feedback-actions button')[1].click();
    expect(document.activeElement?.id).toBe('ka-draft');
  });

  async function askByText(harness: RouterTestingHarness, el: HTMLElement) {
    leftButton(el).click();
    await harness.fixture.whenStable();
    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Was ist eine Franchise?';
    input.dispatchEvent(new Event('input'));
    await harness.fixture.whenStable();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.read-aloud')).not.toBeNull();
    });
    return el.querySelector<HTMLButtonElement>('.read-aloud')!;
  }

  it('reads a finished answer aloud through the TTS service', async () => {
    // jsdom cannot make URLs for Blobs; the audio element only needs some URL.
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:antwort');
    vi.spyOn(URL, 'revokeObjectURL').mockReturnValue(undefined);
    const { harness, el } = await open();
    const button = await askByText(harness, el);
    expect(button.textContent).toContain('Vorlesen');

    button.click();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.read-aloud')?.textContent).toContain('Vorlesen stoppen');
    });
    expect(speech.speak).toHaveBeenCalledWith('Salut! Eine Antwort.');
    harness.fixture.destroy();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:antwort');
    vi.restoreAllMocks();
  });

  it('keeps the chat working when reading aloud fails', async () => {
    speech.speak.mockRejectedValueOnce(new SpeechError('Vorlesen ist gerade nicht erreichbar.'));
    const { harness, el } = await open();
    const button = await askByText(harness, el);

    button.click();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(document.body.textContent).toContain('Vorlesen ist gerade nicht erreichbar.');
    });
    expect(el.querySelector('.read-aloud')?.textContent).toContain('Vorlesen');
    expect(el.querySelector('.ai .bubble.bot p')?.textContent).toContain('Eine Antwort.');
  });

  it('offers a hands-free conversation in the header and on the empty screen', async () => {
    const { el } = await open();
    expect(el.querySelector('.header .call-start')?.getAttribute('aria-label')).toBe(
      'Gespräch starten',
    );
    expect(el.querySelector('.empty .call-pill')?.textContent).toContain('Gespräch starten');
  });

  async function switchToText(harness: RouterTestingHarness, el: HTMLElement) {
    leftButton(el).click();
    await harness.fixture.whenStable();
    expect(el.querySelector('#ka-draft')).not.toBeNull();
  }

  it('attaches a document in text input and sends it without text', async () => {
    const { harness, el } = await open();
    await switchToText(harness, el);

    const file = new File(['%PDF'], 'rechnung.pdf', { type: 'application/pdf' });
    const picker = el.querySelector<HTMLInputElement>('input[type=file][multiple]')!;
    Object.defineProperty(picker, 'files', { value: [file], configurable: true });
    picker.dispatchEvent(new Event('change'));
    await harness.fixture.whenStable();
    expect(el.querySelector('.pending-files')?.textContent).toContain('rechnung.pdf');

    el.querySelector<HTMLButtonElement>('button.send')!.click();
    await harness.fixture.whenStable();
    expect(api.ask).toHaveBeenCalledWith({ text: '', files: [file] });
    expect(el.querySelector('.pending-files')).toBeNull();
    expect(el.querySelector('.sent-files')?.textContent).toContain('rechnung.pdf');
    const link = el.querySelector<HTMLAnchorElement>('.sent-files a.file-chip')!;
    expect(link.href).toMatch(/^blob:/);
    expect(link.target).toBe('_blank');
    expect(link.querySelector('.file-type.is-pdf')?.getAttribute('aria-label')).toBe('PDF');
  });

  function pick(el: HTMLElement, selector: string, files: File[]) {
    const input = el.querySelector<HTMLInputElement>(selector)!;
    Object.defineProperty(input, 'files', { value: files, configurable: true });
    input.dispatchEvent(new Event('change'));
  }

  it('offers attaching next to the microphone', async () => {
    const { harness, el } = await open();
    expect(rightButton(el).getAttribute('aria-label')).toBe('Dokument oder Foto hinzufügen');

    pick(el, 'input[type=file][multiple]', [
      new File(['%PDF'], 'a.pdf', { type: 'application/pdf' }),
    ]);
    await harness.fixture.whenStable();
    expect(el.querySelector('.dock .pending-files')?.textContent).toContain('a.pdf');
  });

  it('refuses other file types and too large files, naming the file and the reason', async () => {
    const { harness, el } = await open();
    const toast = () => [...document.querySelectorAll('.ka-toast')].at(-1)?.textContent ?? '';
    pick(el, 'input[type=file][multiple]', [new File(['MZ'], 'virus.exe')]);
    await harness.fixture.whenStable();
    expect(el.querySelector('.pending-files')).toBeNull();
    expect(toast()).toContain('«virus.exe» wurde nicht hinzugefügt');

    const big = new File(['%PDF'], 'gross.pdf', { type: 'application/pdf' });
    Object.defineProperty(big, 'size', { value: 16 * 1024 * 1024 });
    pick(el, 'input[type=file][multiple]', [big]);
    await harness.fixture.whenStable();
    expect(toast()).toContain('«gross.pdf» ist zu gross (16 MB)');
  });

  it('names camera photos Foto 1.jpg, Foto 2.jpg', async () => {
    const { harness, el } = await open();
    const shot = () => new File(['x'], 'image.jpg', { type: 'image/jpeg' });
    pick(el, 'input[capture]', [shot()]);
    pick(el, 'input[capture]', [shot()]);
    await harness.fixture.whenStable();
    const names = [...el.querySelectorAll('.pending-files .file-name')].map((n) => n.textContent);
    expect(names).toEqual(['Foto 1.jpg', 'Foto 2.jpg']);
  });

  it('frees the preview when a file is removed', async () => {
    const { harness, el } = await open();
    const revoke = vi.spyOn(URL, 'revokeObjectURL');
    pick(el, 'input[type=file][multiple]', [new File(['x'], 'b.png', { type: 'image/png' })]);
    await harness.fixture.whenStable();
    el.querySelector<HTMLButtonElement>('.file-remove')!.click();
    await harness.fixture.whenStable();
    expect(el.querySelector('.pending-files')).toBeNull();
    expect(revoke).toHaveBeenCalledWith(expect.stringMatching(/^blob:/));
  });

  it('goes back from text input to voice only, without leaving', async () => {
    const { harness, el } = await open();
    await switchToText(harness, el);
    el.querySelector<HTMLButtonElement>('button.back')!.click();
    await vi.waitFor(async () => {
      await harness.fixture.whenStable();
      expect(el.querySelector('#ka-draft')).toBeNull();
    });
    expect(TestBed.inject(Router).url).toBe('/assistent');
  });

  it('turns a browser back press in text input into a step back', async () => {
    const { harness, el } = await open();
    await switchToText(harness, el);
    const left = await TestBed.inject(Router).navigateByUrl('/');
    expect(left).toBe(false);
    await vi.waitFor(async () => {
      await harness.fixture.whenStable();
      expect(el.querySelector('#ka-draft')).toBeNull();
    });
  });

  it('leaves to the login screen when there is nothing to step back from', async () => {
    const { harness, el } = await open();
    el.querySelector<HTMLButtonElement>('button.back')!.click();
    await harness.fixture.whenStable();
    expect(TestBed.inject(Router).url).toBe('/');
  });
});

describe('fileTypeOf', () => {
  const file = (name: string, type = '') => new File(['x'], name, { type });

  it('accepts PDF and photos, also without a MIME type', () => {
    expect(fileTypeOf(file('R.PDF', 'application/pdf'))).toEqual({ ext: 'pdf', kind: 'pdf' });
    expect(fileTypeOf(file('IMG_1.HEIC'))?.kind).toBe('image');
    expect(fileTypeOf(file('raw.dng', 'image/x-adobe-dng'))?.kind).toBe('image');
    expect(fileTypeOf(file('', 'image/jpeg'))).toEqual({ ext: 'jpg', kind: 'image' });
  });

  it('refuses other types and disguised files', () => {
    expect(fileTypeOf(file('virus.exe'))).toBeNull();
    expect(fileTypeOf(file('brief.docx'))).toBeNull();
    expect(fileTypeOf(file('rechnung.pdf', 'application/x-msdownload'))).toBeNull();
    expect(fileTypeOf(file('', 'text/plain'))).toBeNull();
  });
});

describe('recorder helpers', () => {
  it('formats durations as m:ss', () => {
    expect(formatDuration(9_400)).toBe('0:09');
    expect(formatDuration(83_000)).toBe('1:23');
  });

  it('scales loudness to bar heights, the loudest reaching the maximum', () => {
    const bars = toBars([0, 0.5, 1, 0.5], 4, 4, 32);
    expect(bars).toEqual([4, 18, 32, 18]);
    expect(toBars([], 3, 5, 30)).toEqual([5, 5, 5]);
  });

  it('finds recordings too short, silent or drowned in noise', () => {
    const speech = [0.02, 0.5, 0.7, 0.03, 0.6, 0.4, 0.02, 0.05, 0.8, 0.3];
    expect(recordingIssue(speech, 500)).toBe('short');
    expect(recordingIssue(new Array(30).fill(0.02), 3000)).toBe('silent');
    expect(recordingIssue(new Array(30).fill(0.6), 3000)).toBe('noisy');
    expect(recordingIssue(speech, 3000)).toBeNull();
  });

  it('warns while recording only once the live bars hold real samples', () => {
    const silent = new Array(26).fill(0.01);
    expect(liveIssue(silent, 1000)).toBeNull();
    expect(liveIssue(silent, 3000)).toBe('silent');
    expect(liveIssue(new Array(26).fill(0.5), 3000)).toBe('noisy');
  });

  it('tells a blocked microphone from a missing or busy one', () => {
    expect(micErrorOf({ name: 'NotAllowedError' })).toBe('denied');
    expect(micErrorOf({ name: 'NotFoundError' })).toBe('nodevice');
    expect(micErrorOf({ name: 'NotReadableError' })).toBe('busy');
    expect(micErrorOf(new Error('?'))).toBe('unsupported');
  });
});
