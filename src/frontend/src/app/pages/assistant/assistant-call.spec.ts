import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { routes } from '../../app.routes';
import { I18n } from '../../i18n/i18n';
import { AskOptions, AssistantApi, Progress, Question, Reply } from './assistant-api';
import { SpeechApi } from './speech-api';
import { VAD_FACTORY, VadCallbacks, VoiceActivityDetector } from './vad';
import { QUEUE_SETTINGS } from './speech-queue';

class FakeVad implements VoiceActivityDetector {
  callbacks!: VadCallbacks;
  start = vi.fn(async () => undefined);
  setMode = vi.fn();
  endTurn = vi.fn();
  destroy = vi.fn();
  say(samples = 8000) {
    this.callbacks.onSpeechStart();
    this.callbacks.onSpeechConfirmed();
    this.callbacks.onSpeechEnd(new Float32Array(samples).fill(0.1));
  }
}

describe('Assistant in a call', () => {
  let vad: FakeVad;
  let ask: ReturnType<typeof vi.fn>;
  let speak: ReturnType<typeof vi.fn>;
  /** What the voice was asked to read, in order. */
  const spoken = () => speak.mock.calls.map(([text]) => text as string);

  beforeEach(() => {
    QUEUE_SETTINGS.sendGapMs = 0; // each request at once; the gap has its own test
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:x');
    vi.spyOn(URL, 'revokeObjectURL').mockReturnValue(undefined);
    vad = new FakeVad();
    speak = vi.fn(async (_text: string) => new Blob(['RIFF']));
    ask = vi.fn(
      async (_question: Question, progress: Progress, _options?: AskOptions): Promise<Reply> => {
        progress.transcript?.('Was kostet die Franchise?');
        progress.text?.('Zwischen 300 und 2500 Franken.');
        return {
          transcript: 'Was kostet die Franchise?',
          // The source sentence comes only with the finished answer.
          answer: 'Zwischen 300 und 2500 Franken. Quelle: BAG.',
          sources: [{ url: 'https://www.bag.admin.ch/franchise', publisher: 'BAG', topic: null }],
          offerHotline: false,
          turnId: 'turn-1',
        };
      },
    );
    TestBed.configureTestingModule({
      providers: [
        provideRouter(routes),
        { provide: AssistantApi, useValue: { newConversation: vi.fn(), ask } },
        { provide: SpeechApi, useValue: { speak } },
        {
          provide: VAD_FACTORY,
          useValue: (callbacks: VadCallbacks) => {
            vad.callbacks = callbacks;
            return vad;
          },
        },
      ],
    });
    TestBed.inject(I18n).lang.set('de');
  });

  afterEach(() => vi.restoreAllMocks());

  async function inCall() {
    const harness = await RouterTestingHarness.create('/assistent');
    const el = harness.routeNativeElement as HTMLElement;
    el.querySelector<HTMLButtonElement>('.call-dock')!.click();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('app-call-bar')?.textContent).toContain('Ich höre zu');
    });
    return { harness, el };
  }

  it('starts from the start screen and the header, and hides the microphone stage', async () => {
    const { el } = await inCall();
    expect(el.querySelector('.big-mic')).toBeNull();
    expect(el.querySelector('.call-dock')).toBeNull();
    expect(el.querySelector('.empty')?.textContent).toContain('Sprechen Sie einfach los');
    expect(vad.start).toHaveBeenCalled();
  });

  it('shows each turn as a voice message with its answer, sent as WAV', async () => {
    const { harness, el } = await inCall();
    vad.say();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.ai .bubble.bot p')?.textContent).toContain('300 und 2500');
    });
    // The transcript stays folded until it is asked for.
    expect(el.querySelector('.user-voice .transcript')).toBeNull();
    el.querySelector<HTMLButtonElement>('.user-voice .chip')!.click();
    harness.fixture.detectChanges();
    expect(el.querySelector('.user-voice .transcript')?.textContent).toContain(
      'Was kostet die Franchise?',
    );
    const [question, , options] = ask.mock.calls[0] as [{ audio: Blob }, Progress, AskOptions];
    expect(question.audio.type).toBe('audio/wav');
    expect(options.signal).toBeInstanceOf(AbortSignal);
    expect(options.spoken).toBe(true);
    // The first sentence with the greeting while the answer is written, then what the answer adds.
    await vi.waitFor(() =>
      expect(spoken()).toEqual(
        expect.arrayContaining(['Grüezi! Zwischen 300 und 2500 Franken.', 'Quelle: BAG.']),
      ),
    );
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector<HTMLButtonElement>('.ka-read-aloud')?.disabled).toBe(true);
    });
    // Like a typed answer: its sources below it, and thumbs to rate it.
    expect(el.querySelector('.ai .source')?.getAttribute('href')).toBe(
      'https://www.bag.admin.ch/franchise',
    );
    expect(el.querySelector('.ai .ka-rating')).not.toBeNull();
  });

  it('greets aloud in the language of the answer', async () => {
    ask.mockImplementationOnce(async (_question: Question, progress: Progress) => {
      progress.text?.('Entre 300 et 2500 francs.', 'fr');
      return {
        transcript: 'Combien coûte la franchise ?',
        answer: 'Entre 300 et 2500 francs.',
        sources: [],
        offerHotline: false,
        language: 'fr',
      };
    });
    await inCall();
    vad.say();
    await vi.waitFor(() => expect(spoken()).toContain('Bonjour! Entre 300 et 2500 francs.'));
  });

  it('does not greet twice when the answer already greets (reply to a bare greeting)', async () => {
    const fixed = 'Buongiorno! Sono Salus, l’assistente IA della CSS. Che cosa desidera sapere?';
    ask.mockResolvedValueOnce({ transcript: 'Ciao', answer: fixed, sources: [], offerHotline: false, language: 'it' });
    await inCall();
    vad.say();
    await vi.waitFor(() => expect(spoken()).toContain('Buongiorno!'));
    expect(spoken().join(' ')).not.toMatch(/Buongiorno!\s*Buongiorno!/);
  });

  it('greets once when the answer comes whole, without text written before it', async () => {
    // As the backend's fixed refusal of a medical question: no preview, only the finished answer.
    ask.mockResolvedValueOnce({
      transcript: 'Buongiorno, sono malato, che cosa devo fare?',
      answer: 'Non posso rispondere a domande mediche.',
      sources: [],
      offerHotline: true,
      language: 'it',
    });
    await inCall();
    vad.say();
    await vi.waitFor(() => expect(spoken().join(' ')).toContain('Non posso rispondere a domande mediche.'));
    expect(spoken().join(' ').match(/Buongiorno!/g)).toHaveLength(1);
  });

  it('reads an error out without a greeting, and greets the next answer', async () => {
    ask.mockRejectedValueOnce(new Error('POST /ask/stream failed with 502'));
    const { harness, el } = await inCall();
    vad.say();
    await vi.waitFor(() =>
      expect(spoken()).toContain(
        'Entschuldigung, das hat nicht geklappt. Bitte versuchen Sie es noch einmal.',
      ),
    );
    expect(spoken().some((text) => text.startsWith('Grüezi!'))).toBe(false);
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.ai .bubble.bot:not(.working)')).not.toBeNull();
    });
    vad.say();
    await vi.waitFor(() => expect(spoken()).toContain('Grüezi! Zwischen 300 und 2500 Franken.'));
  });

  it('drops the sentences a check replaced, unheard, and reads the valid answer', async () => {
    ask.mockImplementationOnce(async (_question: Question, progress: Progress) => {
      progress.text?.('Die Franchise beträgt 4321 Franken.', 'de');
      return {
        transcript: 'Was kostet die Franchise?',
        answer: 'Die Franchise ist ein fester Jahresbetrag.',
        sources: [],
        offerHotline: false,
        language: 'de',
      };
    });
    const { harness, el } = await inCall();
    vad.say();
    await vi.waitFor(() =>
      expect(spoken()).toEqual(
        expect.arrayContaining(['Grüezi!', 'Die Franchise ist ein fester Jahresbetrag.']),
      ),
    );
    // No "Ich korrigiere mich": the replaced sentence is cancelled before anything is read.
    expect(spoken()).not.toContain('Ich korrigiere mich.');
    const replaced = speak.mock.calls.find(([text]) => text === 'Grüezi! Die Franchise beträgt 4321 Franken.');
    expect((replaced?.[2] as AbortSignal).aborted).toBe(true);
    // The chat keeps only the valid answer.
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.ai .bubble.bot p')?.textContent).not.toContain('4321');
    });
  });

  /** A turn whose request is aborted, as when the caller goes on before the answer begins. */
  const abortable = () =>
    ask.mockImplementationOnce(
      (_question: Question, _progress: Progress, options?: AskOptions) =>
        new Promise<Reply>((_resolve, reject) =>
          options!.signal!.addEventListener('abort', () =>
            reject(new DOMException('', 'AbortError')),
          ),
        ),
    );

  /** The caller speaks, then goes on before the answer begins. */
  async function goOnSpeaking() {
    abortable();
    const { harness, el } = await inCall();
    vad.say();
    harness.fixture.detectChanges();
    const bubble = el.querySelector('.user-voice');
    expect(bubble).not.toBeNull();
    vad.callbacks.onSpeechStart();
    vad.callbacks.onSpeechConfirmed();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.ai')).toBeNull();
    });
    return { harness, el, bubble };
  }

  it('keeps a turn the caller goes on with, marked as being added to, without its answer', async () => {
    const { el, bubble } = await goOnSpeaking();
    expect(el.querySelectorAll('.user-voice')).toHaveLength(1);
    expect(el.querySelector('.user-voice')).toBe(bubble);
    expect(el.querySelector('.user-voice .continuing')?.textContent).toContain('Wird ergänzt');
  });

  it('sends the whole turn from the same bubble, and still greets', async () => {
    const { harness, el, bubble } = await goOnSpeaking();
    const before = bubble!.querySelector('.duration')?.textContent;
    vad.callbacks.onSpeechEnd(new Float32Array(48000).fill(0.1));
    // The greeting was not used up: the answer to the whole turn still starts with it.
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.ai .bubble.bot p')?.textContent?.trim()).toMatch(/^Grüezi! /);
    });
    expect(el.querySelectorAll('.user-voice')).toHaveLength(1);
    expect(el.querySelector('.user-voice')).toBe(bubble); // not removed and added again
    expect(el.querySelector('.user-voice .continuing')).toBeNull();
    expect(bubble!.querySelector('.duration')?.textContent).not.toBe(before);
  });

  it('drops a turn still waiting for the rest when the call ends', async () => {
    const { harness, el } = await goOnSpeaking();
    el.querySelector<HTMLButtonElement>('.hang-up')!.click();
    harness.fixture.detectChanges();
    expect(el.querySelectorAll('.user-voice')).toHaveLength(0);
  });

  it('shows the microphone and hanging up, no "Fertig"', async () => {
    const { el } = await inCall();
    vad.callbacks.onSpeechStart();
    vad.callbacks.onSpeechConfirmed();
    const buttons = [...el.querySelectorAll('app-call-bar button')];
    expect(buttons).toEqual([el.querySelector('.mic'), el.querySelector('.hang-up')]);
  });

  it('mutes and unmutes with the microphone, crossed out and saying so while muted', async () => {
    const { harness, el } = await inCall();
    const mic = el.querySelector<HTMLButtonElement>('.mic')!;
    expect(mic.textContent).toContain('mic');
    expect(mic.classList).not.toContain('is-muted');

    mic.click();
    harness.fixture.detectChanges();
    expect(mic.classList).toContain('is-muted');
    expect(mic.textContent).toContain('mic_off');
    expect(mic.getAttribute('aria-pressed')).toBe('true');
    expect(el.querySelector('app-call-bar')?.textContent).toContain('Mikrofon aus');

    mic.click();
    harness.fixture.detectChanges();
    expect(mic.classList).not.toContain('is-muted');
    expect(el.querySelector('app-call-bar')?.textContent).not.toContain('Mikrofon aus');
  });

  it('hangs up with the button and with Escape, back to the normal composer', async () => {
    const { harness, el } = await inCall();
    el.querySelector<HTMLButtonElement>('.hang-up')!.click();
    harness.fixture.detectChanges();
    expect(el.querySelector('app-call-bar')).toBeNull();
    expect(vad.destroy).toHaveBeenCalledTimes(1);

    el.querySelector<HTMLButtonElement>('.call-dock')!.click();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('app-call-bar')).not.toBeNull();
    });
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    harness.fixture.detectChanges();
    expect(el.querySelector('app-call-bar')).toBeNull();
  });
});
