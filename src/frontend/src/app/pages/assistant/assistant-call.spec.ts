import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { routes } from '../../app.routes';
import { I18n } from '../../i18n/i18n';
import { AssistantApi, Question, Reply, StreamHandlers } from './assistant-api';
import { SpeechApi } from './speech-api';
import { VAD_FACTORY, VadCallbacks, VoiceActivityDetector } from './vad';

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

  beforeEach(() => {
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:x');
    vi.spyOn(URL, 'revokeObjectURL').mockReturnValue(undefined);
    vad = new FakeVad();
    ask = vi.fn(
      async (
        _question: Question,
        handlers: StreamHandlers,
        _signal?: AbortSignal,
      ): Promise<Reply> => {
        handlers.transcript?.('Was kostet die Franchise?');
        handlers.sentence('Zwischen 300 und 2500 Franken.');
        return {
          transcript: 'Was kostet die Franchise?',
          answer: 'Zwischen 300 und 2500 Franken.',
          sources: [{ url: 'https://www.bag.admin.ch/franchise', publisher: 'BAG', topic: null }],
          offerHotline: false,
          turnId: 'turn-1',
        };
      },
    );
    TestBed.configureTestingModule({
      providers: [
        provideRouter(routes),
        { provide: AssistantApi, useValue: { newConversation: vi.fn(), askStream: ask } },
        { provide: SpeechApi, useValue: { speak: vi.fn(async () => new Blob(['RIFF'])) } },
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
    el.querySelector<HTMLButtonElement>('.call-start')!.click();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('app-call-bar')?.textContent).toContain('Ich höre zu');
    });
    return { harness, el };
  }

  it('starts from the start screen and the header, and hides the microphone stage', async () => {
    const { el } = await inCall();
    expect(el.querySelector('.big-mic')).toBeNull();
    expect(el.querySelector('.call-start')).toBeNull();
    expect(el.querySelector('.empty')?.textContent).toContain('Sprechen Sie einfach los');
    expect(vad.start).toHaveBeenCalled();
  });

  it('shows each turn as a voice message with its answer, sent as WAV', async () => {
    const { harness, el } = await inCall();
    vad.say();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.ai .bubble.bot p')?.textContent).toContain('300 und 2500');
      expect(el.querySelector('.user-voice .transcript')?.textContent).toContain(
        'Was kostet die Franchise?',
      );
    });
    const [question, , signal] = ask.mock.calls[0] as [
      { audio: Blob },
      StreamHandlers,
      AbortSignal,
    ];
    expect(question.audio.type).toBe('audio/wav');
    expect(signal).toBeInstanceOf(AbortSignal);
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

  it('takes a turn back out of the chat when the caller keeps speaking', async () => {
    ask.mockImplementationOnce(
      (_question: Question, _handlers: StreamHandlers, signal?: AbortSignal) =>
        new Promise<Reply>((_resolve, reject) =>
          signal!.addEventListener('abort', () => reject(new DOMException('', 'AbortError'))),
        ),
    );
    const { harness, el } = await inCall();
    vad.say();
    harness.fixture.detectChanges();
    expect(el.querySelectorAll('.user-voice')).toHaveLength(1);

    vad.callbacks.onSpeechStart();
    vad.callbacks.onSpeechConfirmed();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelectorAll('.user-voice')).toHaveLength(0);
    });
  });

  it('hangs up with the button and with Escape, back to the normal composer', async () => {
    const { harness, el } = await inCall();
    el.querySelector<HTMLButtonElement>('.hang-up')!.click();
    harness.fixture.detectChanges();
    expect(el.querySelector('app-call-bar')).toBeNull();
    expect(vad.destroy).toHaveBeenCalledTimes(1);

    el.querySelector<HTMLButtonElement>('.call-start')!.click();
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('app-call-bar')).not.toBeNull();
    });
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    harness.fixture.detectChanges();
    expect(el.querySelector('app-call-bar')).toBeNull();
  });
});
