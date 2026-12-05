import { TestBed } from '@angular/core/testing';
import { MatBottomSheet, MatBottomSheetRef } from '@angular/material/bottom-sheet';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { Subject } from 'rxjs';
import { routes } from '../../app.routes';
import { I18n } from '../../i18n/i18n';
import { AssistantApi, Progress, Question, Rating, RatingDetails, Reply } from './assistant-api';
import { fileTypeOf } from './assistant';
import { formatDuration, liveIssue, micErrorOf, Recording, recordingIssue, toBars } from './recorder';
import { SpeechApi, SpeechError } from './speech-api';

class FakeApi {
  ask = vi.fn(async (question: Question, _progress?: Progress): Promise<Reply> => {
    await new Promise((resolve) => setTimeout(resolve, 30));
    return {
      transcript: 'text' in question ? question.text : 'gesprochen',
      answer: 'Eine Antwort.',
      sources: [],
      offerHotline: false,
      turnId: 'turn-1',
    };
  });
  rate = vi.fn(async (_turnId: string, _rating: Rating, _details?: RatingDetails) => {});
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

  it('shows the compact row while typing, also with the keyboard closed, and sends a typed question', async () => {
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

    expect(api.ask).toHaveBeenCalledWith({ text: 'Was ist eine Franchise?' }, expect.anything());

    // A tap in the chat closes the keyboard; text input stays, in the compact row.
    el.querySelector<HTMLInputElement>('#ka-draft')!.focus();
    el.querySelector('.body')!.dispatchEvent(new Event('pointerdown', { bubbles: true }));
    await harness.fixture.whenStable();
    expect(document.activeElement?.id).not.toBe('ka-draft');
    expect(el.querySelector('.text-row.is-typing #ka-draft')).not.toBeNull();
    expect(el.querySelector('.dock .controls')).toBeNull();

    // The microphone in the row goes back to voice: the full dock, without the field.
    el.querySelector<HTMLButtonElement>('.text-row .to-voice')!.click();
    await harness.fixture.whenStable();
    expect(el.querySelector('.dock .big-mic')).not.toBeNull();
    expect(el.querySelector('#ka-draft')).toBeNull();
    expect(leftButton(el).getAttribute('aria-label')).toBe('Zur Texteingabe wechseln');
    expect(el.querySelector('.user-text')?.textContent).toContain('Was ist eine Franchise?');
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.ai .bubble.bot p')?.textContent).toContain('Grüezi! Eine Antwort.');
    });
    expect(el.querySelector('.ai .avatar img')?.getAttribute('src')).toBe('salus.svg');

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

  it('links the sources below an answer once its text is written out', async () => {
    const url =
      'https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/kostenbeteiligung.html';
    api.ask.mockResolvedValueOnce({
      transcript: 'Was zahle ich?',
      answer: 'Zuerst die Franchise. Quelle: CSS.',
      sources: [
        { url, publisher: 'CSS', topic: 'Kostenbeteiligung bei der CSS mit Rechenbeispiel' },
      ],
      offerHotline: false,
    });
    const { harness, el } = await open();
    leftButton(el).click();
    await harness.fixture.whenStable();
    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Was zahle ich?';
    input.dispatchEvent(new Event('input'));
    harness.fixture.detectChanges();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      const link = el.querySelector<HTMLAnchorElement>('.ai .bubble.bot .sources a.source');
      expect(link?.href).toBe(url);
      expect(link?.target).toBe('_blank');
      expect(link?.rel).toContain('noopener');
      expect(link?.textContent).toContain('CSS');
      expect(link?.textContent).toContain('Kostenbeteiligung bei der CSS mit Rechenbeispiel');
    });
    expect(el.querySelector('.sources')?.getAttribute('aria-label')).toBe('Quellen');
    // An answer without sources has no list.
    expect(el.querySelectorAll('.sources').length).toBe(1);
  });

  /** Sends a typed question to a backend that tells preview first and answers when the test says. */
  async function askWithPreview(preview: string[]) {
    let finish!: (reply: Reply) => void;
    api.ask.mockImplementationOnce(async (_question, progress) => {
      for (const piece of preview) progress?.text?.(piece);
      return new Promise<Reply>((resolve) => (finish = resolve));
    });
    const { harness, el } = await open();
    leftButton(el).click();
    await harness.fixture.whenStable();
    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Was zahle ich?';
    input.dispatchEvent(new Event('input'));
    harness.fixture.detectChanges();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    const answer = () => {
      harness.fixture.detectChanges();
      // What is typed on screen; the text for screen readers is beside it.
      return el.querySelector('.ai .bubble.bot:not(.working) p > [aria-hidden="true"]')?.textContent?.trim();
    };
    return { el, answer, finish: (reply: Reply) => finish(reply) };
  }

  it('types the first sentences while the backend still writes the answer', async () => {
    const { el, answer, finish } = await askWithPreview(['Zuerst die Franchise.', ' Dann 10 %.']);
    await vi.waitFor(() => expect(answer()).toBe('Grüezi! Zuerst die Franchise. Dann 10 %.'));
    // More is to come: no working line any more, the caret stays, nothing below the text yet.
    await new Promise((resolve) => setTimeout(resolve, 80));
    expect(el.querySelector('.bubble.working')).toBeNull();
    expect(el.querySelector('.ai .bubble.bot .caret')).not.toBeNull();
    expect(el.querySelector('.ai .avatar.glow')).not.toBeNull();
    expect(el.querySelector('.ka-rating')).toBeNull();
    expect(el.querySelector('.sources')).toBeNull();
    // Screen readers get nothing yet: a check can still replace the preview.
    expect(el.querySelector('.ai .bubble.bot .ka-sr-only')).toBeNull();
    finish({
      transcript: 'Was zahle ich?',
      answer: 'Zuerst die Franchise. Dann 10 %. Quelle: CSS.',
      sources: [
        { url: 'https://www.css.ch/de/kostenbeteiligung.html', publisher: 'CSS', topic: null },
      ],
      offerHotline: false,
      turnId: 'turn-1',
    });
    await vi.waitFor(() => {
      expect(answer()).toBe('Grüezi! Zuerst die Franchise. Dann 10 %. Quelle: CSS.');
      expect(el.querySelector('.ka-rating')).not.toBeNull();
    });
    expect(el.querySelector('.sources a.source')).not.toBeNull();
    expect(el.querySelector('.ai .bubble.bot .caret')).toBeNull();
    expect(el.querySelector('.ai .bubble.bot .ka-sr-only')?.textContent).toBe(
      'Grüezi! Zuerst die Franchise. Dann 10 %. Quelle: CSS.',
    );
  });

  it('shows the next step and the limits below an answer once its text is written out', async () => {
    const { el, answer, finish } = await askWithPreview(['Sie zahlen 370 Franken.']);
    await vi.waitFor(() => expect(answer()).toBe('Grüezi! Sie zahlen 370 Franken.'));
    expect(el.querySelector('.ka-notes')).toBeNull();
    finish({
      transcript: 'Was zahle ich?',
      answer: 'Sie zahlen 370 Franken.',
      sources: [],
      offerHotline: false,
      nextStep: 'Rechnung in der myCSS-App prüfen.',
      uncertainty: 'Vereinfachtes Beispiel. Der Höchstbetrag gilt für Erwachsene.',
      turnId: 'turn-1',
    });
    await vi.waitFor(() => expect(el.querySelector('.ka-rating')).not.toBeNull());
    const step = el.querySelector('.ai .bubble.bot .ka-notes .next-step');
    expect(step?.querySelector('.ka-note-label')?.textContent?.trim()).toBe('Nächster Schritt');
    expect(step?.querySelector('.ka-note-text')?.textContent?.trim()).toBe(
      'Rechnung in der myCSS-App prüfen.',
    );
    const note = el.querySelector('.ai .bubble.bot .ka-notes .uncertainty');
    expect(note?.querySelector('.ka-note-label')?.textContent?.trim()).toBe('Hinweis');
    expect(note?.querySelector('.ka-note-text')?.textContent?.trim()).toBe(
      'Vereinfachtes Beispiel. Der Höchstbetrag gilt für Erwachsene.',
    );
    // The answer itself is still the first paragraph of the bubble.
    expect(answer()).toBe('Grüezi! Sie zahlen 370 Franken.');
  });

  it('shows no notes below an answer that has none', async () => {
    const { el, finish } = await askWithPreview([]);
    finish({
      transcript: 'Danke',
      answer: 'Gern geschehen.',
      sources: [],
      offerHotline: false,
      turnId: 'turn-1',
    });
    await vi.waitFor(() => expect(el.querySelector('.ka-rating')).not.toBeNull());
    expect(el.querySelector('.ka-notes')).toBeNull();
  });

  it('replaces what it typed when a check changed the answer', async () => {
    const { answer, finish } = await askWithPreview(['Zuerst die Franchise von 300 Franken.']);
    await vi.waitFor(() => expect(answer()).toBe('Grüezi! Zuerst die Franchise von 300 Franken.'));
    finish({
      transcript: 'Was zahle ich?',
      answer: 'Zuerst zahlen Sie die Franchise. Fragen Sie den Kundenservice.',
      sources: [],
      offerHotline: true,
      turnId: 'turn-1',
    });
    // Typed again from where the two differ, not from the greeting.
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(answer()).toMatch(/^Grüezi! Zuerst(?! die)/);
    expect(answer()).not.toContain('300');
    await vi.waitFor(() =>
      expect(answer()).toBe(
        'Grüezi! Zuerst zahlen Sie die Franchise. Fragen Sie den Kundenservice.',
      ),
    );
  });

  it('says that the answer failed in place of what it typed', async () => {
    api.ask.mockImplementationOnce(async (_question, progress) => {
      progress?.text?.('Zuerst die Franchise.');
      throw new Error('POST /ask/stream failed with 502: language model failed');
    });
    const { harness, el } = await open();
    leftButton(el).click();
    await harness.fixture.whenStable();
    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Was zahle ich?';
    input.dispatchEvent(new Event('input'));
    harness.fixture.detectChanges();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      const text = el.querySelector('.ai .bubble.bot:not(.working) p')?.textContent ?? '';
      expect(text).not.toContain('Franchise');
      expect(text.trim().length).toBeGreaterThan(20);
      expect(el.querySelector('.ai .bubble.bot .caret')).toBeNull();
    });
    expect(el.querySelector('.ka-rating')).toBeNull();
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
      expect(el.querySelector('.ka-read-aloud')).not.toBeNull();
    });
    return el.querySelector<HTMLButtonElement>('.ka-read-aloud')!;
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
      expect(el.querySelector('.ka-read-aloud')?.textContent).toContain('Vorlesen stoppen');
    });
    expect(speech.speak).toHaveBeenCalledWith('Grüezi! Eine Antwort.');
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
    expect(el.querySelector('.ka-read-aloud')?.textContent).toContain('Vorlesen');
    expect(el.querySelector('.ai .bubble.bot p')?.textContent).toContain('Eine Antwort.');
  });

  it('offers a hands-free conversation in the dock only', async () => {
    const { el } = await open();
    expect(el.querySelector('.header .call-start')).toBeNull();
    expect(el.querySelector('.header .sound')).toBeNull();
    expect(el.querySelector('.call-dock')?.getAttribute('aria-label')).toBe(
      'Gespräch starten',
    );
    expect(el.querySelector('.empty .call-pill')).toBeNull();
    expect(el.querySelector('.empty img.hero')?.getAttribute('src')).toBe('salus.svg');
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
    expect(api.ask).toHaveBeenCalledWith({ text: '', files: [file] }, expect.anything());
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

  it('offers a conversation next to the microphone, with a phone', async () => {
    const { el } = await open();
    expect(rightButton(el).getAttribute('aria-label')).toBe('Gespräch starten');
    expect(rightButton(el).textContent).toContain('call');
    expect(el.querySelector('.controls')?.textContent).toContain('Gespräch');
    expect(el.querySelector('.controls')?.textContent).not.toContain('Datei');
  });

  it('offers adding a file to a recording under review', async () => {
    const { harness, el } = await open();
    const chat = harness.routeDebugElement!.componentInstance as {
      rec: { set(state: string): void };
      review: { set(clip: object): void };
    };
    chat.review.set({ blob: new Blob(['x']), url: 'blob:x', durationMs: 4000, levels: [] });
    chat.rec.set('review');
    await harness.fixture.whenStable();
    expect(rightButton(el).getAttribute('aria-label')).toBe('Dokument oder Foto hinzufügen');
    expect(el.querySelector('.controls')?.textContent).toContain('Datei');
    expect(el.querySelector('.controls')?.textContent).not.toContain('Gespräch');
  });

  it('sends files waiting while speaking without a question', async () => {
    const { harness, el } = await open();
    const file = new File(['%PDF'], 'a.pdf', { type: 'application/pdf' });
    pick(el, 'input[type=file][multiple]', [file]);
    await harness.fixture.whenStable();
    expect(el.querySelector('.dock .pending-files')?.textContent).toContain('a.pdf');

    el.querySelector<HTMLButtonElement>('.dock .send-files')!.click();
    await harness.fixture.whenStable();
    expect(api.ask).toHaveBeenCalledWith({ text: '', files: [file] }, expect.anything());
    expect(el.querySelector('.dock .pending-files')).toBeNull();
    expect(el.querySelector('.sent-files')?.textContent).toContain('a.pdf');
  });

  it('offers sending the missing document below the answer that asks for it, and sends it at once', async () => {
    api.ask.mockResolvedValueOnce({
      transcript: 'Was zahle ich bei der Rechnung, die ich geschickt habe?',
      answer: 'Ich habe kein Dokument erhalten.',
      sources: [],
      offerHotline: false,
      turnId: 'turn-1',
      askDocument: true,
    });
    const { harness, el } = await open();
    await switchToText(harness, el);
    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Was zahle ich bei der Rechnung, die ich geschickt habe?';
    input.dispatchEvent(new Event('input'));
    await harness.fixture.whenStable();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.offer-document')).not.toBeNull();
    });
    const offer = el.querySelector('.offer-document')!;
    expect(offer.textContent).toContain('Dokument hochladen');
    expect(offer.textContent).toContain('Foto aufnehmen');
    expect(offer.textContent).not.toContain('Meine Dokumente'); // logged out

    const picker = el.querySelector<HTMLInputElement>('input[type=file][multiple]')!;
    const click = vi.spyOn(picker, 'click').mockImplementation(() => {});
    offer.querySelector<HTMLButtonElement>('button')!.click();
    expect(click).toHaveBeenCalled();
    const file = new File(['%PDF'], 'rechnung.pdf', { type: 'application/pdf' });
    pick(el, 'input[type=file][multiple]', [file]);
    await harness.fixture.whenStable();
    expect(api.ask).toHaveBeenLastCalledWith({ text: '', files: [file] }, expect.anything());
    expect(el.querySelector('.offer-document')).toBeNull();
    expect(el.querySelector('.pending-files')).toBeNull();
  });

  it('keeps files picked by hand waiting after an offer was left unused', async () => {
    api.ask.mockResolvedValueOnce({
      transcript: 'Frage',
      answer: 'Ich habe kein Dokument erhalten.',
      sources: [],
      offerHotline: false,
      askDocument: true,
    });
    const { harness, el } = await open();
    await switchToText(harness, el);
    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Frage';
    input.dispatchEvent(new Event('input'));
    await harness.fixture.whenStable();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.offer-document')).not.toBeNull();
    });
    const camera = el.querySelector<HTMLInputElement>('input[capture]')!;
    vi.spyOn(camera, 'click').mockImplementation(() => {});
    // The camera from the offer, cancelled; then the camera in the text field.
    el.querySelectorAll<HTMLButtonElement>('.offer-document button')[1].click();
    el.querySelector<HTMLButtonElement>('.field .field-btn')!.click();
    pick(el, 'input[capture]', [new File(['x'], 'image.jpg', { type: 'image/jpeg' })]);
    await harness.fixture.whenStable();
    expect(api.ask).toHaveBeenCalledTimes(1);
    expect(el.querySelector('.pending-files')?.textContent).toContain('Foto 1');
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

  /** Asks a typed question and waits until the answer is written out; returns its thumbs. */
  async function answered(harness: RouterTestingHarness, el: HTMLElement) {
    await switchToText(harness, el);
    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Was ist eine Franchise?';
    input.dispatchEvent(new Event('input'));
    await harness.fixture.whenStable();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.ka-rating')).not.toBeNull();
    });
    const [up, down] = el.querySelectorAll<HTMLButtonElement>('.ka-rating button');
    return { up, down };
  }

  /** Stands in for the rating sheet: close() ends it with what the person sent, or nothing. */
  function fakeRatingSheet() {
    const closed = new Subject<RatingDetails | undefined>();
    const close = vi.fn((details?: RatingDetails) => {
      closed.next(details);
      closed.complete();
    });
    const open = vi.spyOn(TestBed.inject(MatBottomSheet), 'open').mockReturnValue({
      afterDismissed: () => closed,
      dismiss: close,
    } as unknown as MatBottomSheetRef);
    return { open, close };
  }

  const lastToast = () => [...document.querySelectorAll('.ka-toast')].at(-1)?.textContent ?? '';

  it('offers thumbs below a written-out answer and sends a rating up at once', async () => {
    const { harness, el } = await open();
    const sheet = fakeRatingSheet();
    const { up, down } = await answered(harness, el);
    expect(el.querySelector('.ka-rating')?.getAttribute('aria-label')).toBe('Antwort bewerten');
    expect([up.getAttribute('aria-label'), down.getAttribute('aria-label')]).toEqual([
      'Hilfreich',
      'Nicht hilfreich',
    ]);
    expect([up.getAttribute('aria-pressed'), down.getAttribute('aria-pressed')]).toEqual([
      'false',
      'false',
    ]);

    up.click();
    await harness.fixture.whenStable();
    expect(api.rate).toHaveBeenCalledExactlyOnceWith('turn-1', 'up', undefined);
    expect(up.getAttribute('aria-pressed')).toBe('true');
    expect(up.querySelector('mat-icon')?.classList).toContain('filled');
    expect(sheet.open).not.toHaveBeenCalled();

    // The same thumb again sends nothing new.
    up.click();
    await harness.fixture.whenStable();
    expect(api.rate).toHaveBeenCalledTimes(1);
  });

  it('keeps the keyboard up for a tap on a thumb, so the chat does not move under the finger', async () => {
    const { harness, el } = await open();
    const { up } = await answered(harness, el);
    el.querySelector<HTMLInputElement>('#ka-draft')!.focus();
    await harness.fixture.whenStable();
    const tap = new Event('pointerdown', { bubbles: true, cancelable: true });
    up.dispatchEvent(tap);
    await harness.fixture.whenStable();
    expect(tap.defaultPrevented).toBe(true);
    expect(document.activeElement?.id).toBe('ka-draft');
    expect(el.querySelector('.text-row.is-typing')).not.toBeNull();
  });

  it('sends a rating down at once and the reason when the person gives one', async () => {
    const { harness, el } = await open();
    const sheet = fakeRatingSheet();
    const { up, down } = await answered(harness, el);

    down.click();
    await harness.fixture.whenStable();
    expect(api.rate).toHaveBeenCalledExactlyOnceWith('turn-1', 'down', undefined);
    expect(sheet.open).toHaveBeenCalledTimes(1);
    expect(sheet.open.mock.calls[0][1]).toEqual(
      expect.objectContaining({
        panelClass: 'ka-rating-panel',
        ariaLabel: 'Was war nicht hilfreich?',
      }),
    );
    expect([up.getAttribute('aria-pressed'), down.getAttribute('aria-pressed')]).toEqual([
      'false',
      'true',
    ]);

    sheet.close({ reason: 'wrong', comment: 'Der Betrag stimmt nicht.' });
    await harness.fixture.whenStable();
    expect(api.rate).toHaveBeenLastCalledWith('turn-1', 'down', {
      reason: 'wrong',
      comment: 'Der Betrag stimmt nicht.',
    });
    expect(lastToast()).toContain('Danke für Ihre Rückmeldung');
  });

  it('hands the rated turn to the sheet and sends it only when the person shares it', async () => {
    const { harness, el } = await open();
    const sheet = fakeRatingSheet();
    const { down } = await answered(harness, el);
    // The answer as the person read it: the first one of a chat starts with the greeting.
    const turn = { question: 'Was ist eine Franchise?', answer: 'Grüezi! Eine Antwort.' };

    down.click();
    await harness.fixture.whenStable();
    // The thumb goes out at once, without the text of the turn.
    expect(api.rate).toHaveBeenCalledExactlyOnceWith('turn-1', 'down', undefined);
    expect(sheet.open.mock.calls[0][1]).toEqual(expect.objectContaining({ data: turn }));

    sheet.close({ reason: 'wrong', shared: turn });
    await harness.fixture.whenStable();
    expect(api.rate).toHaveBeenLastCalledWith('turn-1', 'down', { reason: 'wrong', shared: turn });
  });

  it('keeps the rating down when the sheet is closed without a reason', async () => {
    const { harness, el } = await open();
    const sheet = fakeRatingSheet();
    const { down } = await answered(harness, el);
    down.click();
    sheet.close();
    await harness.fixture.whenStable();
    expect(api.rate).toHaveBeenCalledTimes(1);
    expect(down.getAttribute('aria-pressed')).toBe('true');
  });

  it('closes the rating sheet first on a back press', async () => {
    const { harness, el } = await open();
    const sheet = fakeRatingSheet();
    const { down } = await answered(harness, el);
    down.click();
    await harness.fixture.whenStable();
    expect(await TestBed.inject(Router).navigateByUrl('/')).toBe(false);
    expect(sheet.close).toHaveBeenCalledTimes(1);
    expect(TestBed.inject(Router).url).toBe('/assistent');
  });

  it('takes the thumb back and says so when the rating cannot be sent', async () => {
    api.rate.mockRejectedValueOnce(new Error('POST /feedback failed with 502'));
    const { harness, el } = await open();
    const { up } = await answered(harness, el);
    up.click();
    await vi.waitFor(async () => {
      await harness.fixture.whenStable();
      expect(up.getAttribute('aria-pressed')).toBe('false');
    });
    expect(lastToast()).toContain('Die Bewertung konnte nicht gesendet werden');
  });

  async function ask(harness: RouterTestingHarness, el: HTMLElement, text: string) {
    if (!el.querySelector('#ka-draft')) await switchToText(harness, el);
    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = text;
    input.dispatchEvent(new Event('input'));
    await harness.fixture.whenStable();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
  }
  // The visible, typed text only: the <p> also holds a screen-reader copy of the answer.
  const answers = (el: HTMLElement) =>
    [...el.querySelectorAll('.ai .bubble.bot:not(.working) p > span[aria-hidden="true"]')].map(
      (span) => span.textContent?.trim(),
    );

  it('greets in the language of the app', async () => {
    TestBed.inject(I18n).lang.set('fr');
    const { harness, el } = await open();
    await ask(harness, el, 'Qu’est-ce qu’une franchise ?');
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(answers(el)).toEqual(['Bonjour! Eine Antwort.']);
    });
  });

  it('greets in the language of the answer, which follows the question, not the app', async () => {
    TestBed.inject(I18n).lang.set('en');
    api.ask.mockImplementationOnce(async (_question, progress) => {
      progress?.text?.('Eine Antwort.', 'de');
      return { transcript: 'Was ist eine Franchise?', answer: 'Eine Antwort.', sources: [], offerHotline: false, language: 'de' };
    });
    const { harness, el } = await open();
    await ask(harness, el, 'Was ist eine Franchise?');
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(answers(el)[0]).toMatch(/^Grüezi! Eine Antwort\./);
    });
  });

  it('greets in the language of a finished answer that came without a preview', async () => {
    TestBed.inject(I18n).lang.set('en');
    api.ask.mockResolvedValueOnce({
      transcript: 'Che cos’è la franchigia?',
      answer: 'Una risposta.',
      sources: [],
      offerHotline: false,
      language: 'it',
    });
    const { harness, el } = await open();
    await ask(harness, el, 'Che cos’è la franchigia?');
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(answers(el)[0]).toMatch(/^Buongiorno! Una risposta\./);
    });
  });

  it('does not greet twice when the answer already greets (reply to a bare greeting)', async () => {
    api.ask.mockResolvedValueOnce({
      transcript: 'Ciao',
      answer: 'Buongiorno! Sono Salus.',
      sources: [],
      offerHotline: false,
      language: 'it',
    });
    const { harness, el } = await open();
    await ask(harness, el, 'Ciao');
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(answers(el)[0]).toMatch(/^Buongiorno! Sono Salus\./);
    });
    expect(answers(el)[0]).not.toMatch(/Buongiorno!\s*Buongiorno!/);
  });

  it('does not greet in front of an error, and greets the next answer instead', async () => {
    api.ask.mockRejectedValueOnce(new Error('POST /ask failed with 502'));
    const { harness, el } = await open();
    await ask(harness, el, 'Was ist eine Franchise?');
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(answers(el)).toEqual([
        'Entschuldigung, das hat nicht geklappt. Bitte versuchen Sie es noch einmal.',
      ]);
    });
    await ask(harness, el, 'Was ist eine Franchise?');
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      // The start, as in the tests above: the text is there twice once it is typed out
      // (for screen readers and as typed), so the whole of it matched only before the first tick.
      expect(answers(el)[1]).toMatch(/^Grüezi! Eine Antwort\./);
    });
  });

  /** The first question stays unanswered until `finish` is called. */
  function holdFirstAnswer() {
    let finish!: () => void;
    api.ask.mockImplementationOnce(
      () =>
        new Promise<Reply>((resolve) => {
          finish = () =>
            resolve({ transcript: 'Frage', answer: 'Eine Antwort.', sources: [], offerHotline: false });
        }),
    );
    return () => finish();
  }

  it('sends no second text question while the first answer is pending', async () => {
    const finish = holdFirstAnswer();
    const { harness, el } = await open();
    await ask(harness, el, 'Was ist eine Franchise?');
    await ask(harness, el, 'Und der Selbstbehalt?');
    harness.fixture.detectChanges();
    expect(api.ask).toHaveBeenCalledTimes(1);
    expect(el.querySelector('button.send')?.classList).toContain('is-disabled');
    // The draft waits, and goes out once the answer is there.
    expect(el.querySelector<HTMLInputElement>('#ka-draft')!.value).toBe('Und der Selbstbehalt?');
    finish();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('button.send')?.classList).not.toContain('is-disabled');
    });
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    expect(api.ask).toHaveBeenCalledTimes(2);
  });

  it('keeps a voice message for review while an answer is pending, and sends it after', async () => {
    const finish = holdFirstAnswer();
    const { harness, el } = await open();
    await ask(harness, el, 'Was ist eine Franchise?');
    // A recording ready to send, as after releasing the microphone.
    const page = harness.routeDebugElement!.componentInstance as {
      review: { set(r: Recording): void };
      rec: { set(s: string): void };
    };
    page.review.set({ blob: new Blob(['x']), url: 'blob:frage', durationMs: 2000, levels: [0.3, 0.4] });
    page.rec.set('review');
    harness.fixture.detectChanges();
    const send = () => el.querySelector<HTMLButtonElement>('.big-mic.is-send')!;
    expect(send().classList).toContain('is-disabled');
    send().click();
    await harness.fixture.whenStable();
    expect(api.ask).toHaveBeenCalledTimes(1);
    expect(send()).not.toBeNull(); // still there to send later
    finish();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(send().classList).not.toContain('is-disabled');
    });
    send().click();
    await vi.waitFor(() => expect(api.ask).toHaveBeenCalledTimes(2));
  });

  it('offers no rating for a reply that did not come from the backend', async () => {
    api.ask.mockRejectedValueOnce(new Error('POST /ask failed with 502'));
    const { harness, el } = await open();
    await switchToText(harness, el);
    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Was ist eine Franchise?';
    input.dispatchEvent(new Event('input'));
    await harness.fixture.whenStable();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.ai .bubble.bot p')?.textContent?.trim()).toMatch(/noch einmal\.$/);
    });
    expect(el.querySelector('.ka-rating')).toBeNull();
  });

  it('goes back from text input to voice first, then leaves', async () => {
    const { harness, el } = await open();
    const router = TestBed.inject(Router);
    const start = router.url;
    await switchToText(harness, el);
    el.querySelector<HTMLButtonElement>('button.back')!.click();
    await harness.fixture.whenStable();
    expect(router.url).toBe(start);
    expect(el.querySelector('#ka-draft')).toBeNull();
    expect(el.querySelector('.dock .big-mic')).not.toBeNull();

    el.querySelector<HTMLButtonElement>('button.back')!.click();
    await harness.fixture.whenStable();
    expect(router.url).toBe('/');
  });

  it('lets a browser back press in text input return to voice first', async () => {
    const { harness, el } = await open();
    const router = TestBed.inject(Router);
    await switchToText(harness, el);
    expect(await router.navigateByUrl('/')).toBe(false);
    await harness.fixture.whenStable();
    expect(el.querySelector('#ka-draft')).toBeNull();
    expect(await router.navigateByUrl('/')).toBe(true);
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

describe('Assistant, stored chat', () => {
  const stored = [
    {
      id: 1,
      role: 'user',
      text: 'Was muss ich zahlen?',
      input_type: 'text',
      answer: null,
      documents: [{ id: 7, filename: 'rechnung.pdf' }],
    },
    { id: 2, role: 'assistant', text: 'Sie zahlen 200 Franken.', input_type: null, answer: { type: 'answer' }, documents: [] },
  ];
  let api: { ask: ReturnType<typeof vi.fn>; newConversation: ReturnType<typeof vi.fn>; openChat: ReturnType<typeof vi.fn> };

  beforeEach(() => {
    localStorage.setItem('css.auth', JSON.stringify({ token: 'tok', user: { id: 1 } }));
    api = { ask: vi.fn(), newConversation: vi.fn(), openChat: vi.fn(async () => stored) };
    micPermissionIs('prompt');
    TestBed.configureTestingModule({
      providers: [provideRouter(routes), { provide: AssistantApi, useValue: api }],
    });
    TestBed.inject(I18n).lang.set('de');
  });

  afterEach(() => localStorage.clear());

  it('shows the messages of the chat in the link, with its document', async () => {
    const harness = await RouterTestingHarness.create('/assistent?chat=chat-1');
    await harness.fixture.whenStable();
    harness.detectChanges();
    const el = harness.routeNativeElement as HTMLElement;
    expect(api.openChat).toHaveBeenCalledWith('chat-1');
    expect(el.querySelector('.bubble.user')?.textContent).toContain('Was muss ich zahlen?');
    expect(el.querySelector('.bubble.bot')?.textContent).toContain('Sie zahlen 200 Franken.');
    expect(el.querySelector('.user-text .file-chip')?.textContent).toContain('rechnung.pdf');
    // Already there when the chat opens: no entrance animation.
    expect(el.querySelector('.user-text')?.classList).not.toContain('bubble-now');
    expect(el.querySelector('.ai')?.classList).not.toContain('ai-in');
  });

  it('does not greet again when a reopened chat goes on', async () => {
    api.ask.mockResolvedValueOnce({ transcript: 'Und danach?', answer: 'Danach 10 %.', sources: [], offerHotline: false });
    const harness = await RouterTestingHarness.create('/assistent?chat=chat-1');
    await harness.fixture.whenStable();
    harness.detectChanges();
    const el = harness.routeNativeElement as HTMLElement;
    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Und danach?';
    input.dispatchEvent(new Event('input'));
    await harness.fixture.whenStable();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    await vi.waitFor(() => {
      harness.detectChanges();
      const texts = [...el.querySelectorAll('.bubble.bot:not(.working) p')].map((p) => p.textContent?.trim());
      // The text is in the bubble twice: once typed out, once whole for screen readers.
      expect(texts.at(-1)).toMatch(/^Danach 10 %\./);
    });
  });

  it('opens no stored chat when logged out', async () => {
    localStorage.clear();
    await RouterTestingHarness.create('/assistent?chat=chat-1');
    expect(api.openChat).not.toHaveBeenCalled();
  });

  it('starts a new chat with all documents attached, and each can be removed', async () => {
    const doc = (id: number, filename: string) => ({
      id,
      origin: 'insurer',
      filename,
      content_type: 'application/pdf',
      size_bytes: 2048,
      chat_id: null,
      chat_title: null,
      created_at: '2026-11-20T08:00:00Z',
    });
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify([doc(9, 'neu.pdf'), doc(8, 'alt.pdf')]))),
    );
    api.ask.mockResolvedValue({ transcript: 'Wie viel?', answer: 'Sie zahlen 80 Franken.', sources: [], offerHotline: false, turnId: 't' });
    const harness = await RouterTestingHarness.create('/assistent');
    const el = harness.routeNativeElement as HTMLElement;
    await vi.waitFor(() => {
      harness.detectChanges();
      expect(el.querySelectorAll('.pending-files li')).toHaveLength(2);
    });
    el.querySelector<HTMLButtonElement>('.pending-files li:last-child button')!.click();
    harness.detectChanges();
    expect(el.querySelector('.pending-files')?.textContent).not.toContain('alt.pdf');

    harness.routeDebugElement!.componentInstance.inputMode.set('text');
    harness.detectChanges();
    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Wie viel?';
    input.dispatchEvent(new Event('input'));
    await harness.fixture.whenStable();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    await harness.fixture.whenStable();
    expect(api.ask).toHaveBeenCalledWith({ text: 'Wie viel?', documentIds: [9] }, expect.anything());
    vi.unstubAllGlobals();
  });

  it('stays on the microphone when documents are picked from "Meine Dokumente"', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('[]')));
    const harness = await RouterTestingHarness.create('/assistent');
    const chat = harness.routeDebugElement!.componentInstance;
    chat.link([{ id: 8, filename: 'alt.pdf' }]);
    harness.detectChanges();
    expect(chat.inputMode()).toBe('voice');
    vi.unstubAllGlobals();
  });

  it('attaches nothing to a reopened chat', async () => {
    const fetch = vi.fn(async () => new Response('[]'));
    vi.stubGlobal('fetch', fetch);
    await RouterTestingHarness.create('/assistent?chat=chat-1');
    expect(fetch).not.toHaveBeenCalledWith(expect.stringContaining('/documents'), expect.anything());
    vi.unstubAllGlobals();
  });

  it('asks about a document from "Meine Dokumente" by its id', async () => {
    const statement = {
      id: 8,
      origin: 'insurer',
      filename: 'leistungsabrechnung.pdf',
      content_type: 'application/pdf',
      size_bytes: 2048,
      chat_id: null,
      chat_title: null,
      created_at: '2026-11-20T08:00:00Z',
    };
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify([statement]))));
    api.ask.mockResolvedValue({ transcript: 'Was muss ich zahlen?', answer: 'Sie zahlen 80 Franken.', sources: [], offerHotline: false, turnId: 't' });
    const harness = await RouterTestingHarness.create('/assistent?document=8');
    const el = harness.routeNativeElement as HTMLElement;
    await vi.waitFor(() => {
      harness.detectChanges();
      expect(el.querySelector('.pending-files')?.textContent).toContain('leistungsabrechnung.pdf');
    });

    // A file goes along with it, not in its place.
    const photo = new File(['jpg'], 'foto.jpg', { type: 'image/jpeg' });
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:foto');
    const picker = el.querySelector<HTMLInputElement>('input[type=file][multiple]')!;
    Object.defineProperty(picker, 'files', { value: [photo], configurable: true });
    picker.dispatchEvent(new Event('change'));
    await harness.fixture.whenStable();
    expect(el.querySelectorAll('.pending-files li')).toHaveLength(2);

    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Was muss ich zahlen?';
    input.dispatchEvent(new Event('input'));
    await harness.fixture.whenStable();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    await harness.fixture.whenStable();
    expect(api.ask).toHaveBeenCalledWith(
      { text: 'Was muss ich zahlen?', files: [photo], documentIds: [8] },
      expect.anything(),
    );
    vi.restoreAllMocks();
    expect(el.querySelector('.pending-files')).toBeNull();
    const sent = [...el.querySelectorAll('.user-text .file-chip')].map((c) => c.textContent);
    expect(sent.join(' ')).toContain('foto.jpg');
    expect(sent.join(' ')).toContain('leistungsabrechnung.pdf');
    vi.unstubAllGlobals();
  });
});
