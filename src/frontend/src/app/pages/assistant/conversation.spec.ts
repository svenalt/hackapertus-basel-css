import { TestBed } from '@angular/core/testing';
import { I18n } from '../../i18n/i18n';
import { de } from '../../i18n/messages/de';
import { CALL_SETTINGS, CallHost, CANNOT_SPEAK, Conversation, FILLERS } from './conversation';
import { AudioPlayer, PlayResult } from './player';
import { SpeechApi, SpeechError } from './speech-api';
import { VAD_FACTORY, VadCallbacks, VoiceActivityDetector } from './vad';
import { QUEUE_SETTINGS } from './speech-queue';

const SAID_FILLERS = FILLERS.map((key) => de[key]);
const SAID_CANNOT_SPEAK = de[CANNOT_SPEAK];

class FakeVad implements VoiceActivityDetector {
  callbacks!: VadCallbacks;
  mode: 'listening' | 'botSpeaking' = 'listening';
  start = vi.fn(async () => undefined);
  endTurn = vi.fn();
  destroy = vi.fn();
  setMode(mode: 'listening' | 'botSpeaking') {
    this.mode = mode;
  }
  /** The caller says something of `samples` length (speech, pause, end). */
  say(samples = 1600) {
    this.callbacks.onSpeechStart();
    this.callbacks.onSpeechConfirmed();
    this.callbacks.onSpeechEnd(new Float32Array(samples).fill(0.1));
  }
}

class FakePlayer {
  playing = false;
  volume = 1;
  played: string[] = [];
  private finish?: (result: PlayResult) => void;
  unlock = vi.fn();
  play = vi.fn((url: string) => {
    this.stop();
    this.played.push(url);
    this.playing = true;
    this.volume = 1;
    return new Promise<PlayResult>((resolve) => {
      this.finish = (result) => {
        this.playing = false;
        this.finish = undefined;
        resolve(result);
      };
    });
  });
  stop = vi.fn(() => this.finish?.('stopped'));
  setVolume = vi.fn((volume: number) => (this.volume = volume));
  end() {
    this.finish?.('ended');
  }
}

/** The text a blob was made from: the fake object URL is "blob:" plus that text. */
type Labelled = Blob & { label?: string };

class FakeSpeech {
  speak = vi.fn(async (text: string, _language?: string, _signal?: AbortSignal) => {
    const blob: Labelled = new Blob([text]);
    blob.label = text;
    return blob;
  });
}

interface FakeTurn {
  audio: Float32Array;
  signal: AbortSignal;
  /** One sentence of the answer, while it is still being written. */
  sentence: (text: string) => void;
  /** The whole answer: its sentences (by default the text as one), then done. */
  reply: (text: string, sentences?: string[]) => void;
  /** The backend replaced the answer: the sentences so far are void. */
  retract: () => void;
}

/** A host whose answers the test hands out one by one. */
class FakeHost implements CallHost {
  turns: FakeTurn[] = [];
  notice = vi.fn();
  private nextId = 1;
  answer(
    audio: Float32Array,
    signal: AbortSignal,
    sentence: (text: string, language?: string) => void,
    retract: () => void,
  ) {
    return new Promise<{ id: number; text: string } | null>((resolve) => {
      signal.addEventListener('abort', () => resolve(null));
      // Like /ask/stream, each sentence comes with the language of the answer.
      const say = (text: string) => sentence(text, 'de');
      this.turns.push({
        audio,
        signal,
        sentence: say,
        retract,
        reply: (text, sentences = [text]) => {
          sentences.forEach((part) => say(part));
          resolve({ id: this.nextId++, text });
        },
      });
    });
  }
}

const flush = () => vi.advanceTimersByTimeAsync(0);

describe('Conversation', () => {
  let vad: FakeVad;
  let player: FakePlayer;
  let speech: FakeSpeech;
  let host: FakeHost;
  let call: Conversation;

  beforeEach(() => {
    QUEUE_SETTINGS.sendGapMs = 0; // each request at once; the gap has its own test
    vi.useFakeTimers();
    vi.spyOn(URL, 'createObjectURL').mockImplementation(
      (blob) => `blob:${(blob as Labelled).label}`,
    );
    vi.spyOn(URL, 'revokeObjectURL').mockReturnValue(undefined);
    vad = new FakeVad();
    player = new FakePlayer();
    speech = new FakeSpeech();
    host = new FakeHost();
    TestBed.configureTestingModule({
      providers: [
        Conversation,
        { provide: AudioPlayer, useValue: player },
        { provide: SpeechApi, useValue: speech },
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
    call = TestBed.inject(Conversation);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  async function started() {
    expect(await call.start(host)).toBe(true);
    await flush();
  }

  /** Lets the bot answer `text` and start speaking it. */
  async function answered(text: string) {
    host.turns.at(-1)!.reply(text);
    await flush();
    expect(call.state()).toBe('botSpeaking');
  }

  it('listens, sends the turn, reads the answer aloud and listens again', async () => {
    await started();
    expect(player.unlock).toHaveBeenCalled();
    expect(call.state()).toBe('listening');
    // The filler phrases are fetched once at the start.
    expect(speech.speak.mock.calls.map(([text]) => text)).toEqual([
      ...SAID_FILLERS,
      SAID_CANNOT_SPEAK,
    ]);

    vad.callbacks.onSpeechStart();
    expect(call.state()).toBe('userSpeaking');
    vad.callbacks.onSpeechConfirmed();
    vad.callbacks.onSpeechEnd(new Float32Array(1600));
    expect(call.state()).toBe('thinking');
    expect(host.turns[0].audio).toHaveLength(1600);

    await answered('Die Franchise beträgt 300 Franken.');
    expect(speech.speak).toHaveBeenLastCalledWith(
      'Die Franchise beträgt 300 Franken.',
      'de',
      expect.any(AbortSignal),
    );
    expect(player.played).toEqual(['blob:Die Franchise beträgt 300 Franken.']);
    expect(vad.mode).toBe('botSpeaking');

    player.end();
    await flush();
    expect(call.state()).toBe('listening');
    expect(vad.mode).toBe('listening');
  });

  it('plays a filler phrase only when the answer takes a while', async () => {
    await started();
    vad.say();
    host.turns[0].reply('Schnell.');
    await vi.advanceTimersByTimeAsync(CALL_SETTINGS.fillerAfterMs + 100);
    expect(player.played).toEqual(['blob:Schnell.']);
    player.end();
    await flush();

    vad.say();
    await vi.advanceTimersByTimeAsync(CALL_SETTINGS.fillerAfterMs);
    expect(player.played.at(-1)).toBe(`blob:${SAID_FILLERS[0]}`);
    // The answer waits for the filler phrase to finish.
    host.turns[1].reply('Langsam.');
    await flush();
    expect(player.played.at(-1)).toBe(`blob:${SAID_FILLERS[0]}`);
    player.end();
    await flush();
    expect(player.played.at(-1)).toBe('blob:Langsam.');
  });

  it('turns the bot down when the caller starts speaking, and stops it once it is speech', async () => {
    await started();
    vad.say();
    await answered('Eine lange Antwort.');
    await vi.advanceTimersByTimeAsync(CALL_SETTINGS.echoGuardMs + 50);

    // A cough: quieter for a moment, then on as before.
    vad.callbacks.onSpeechStart();
    expect(player.volume).toBe(CALL_SETTINGS.duckVolume);
    vad.callbacks.onMisfire();
    expect(player.volume).toBe(1);
    expect(call.state()).toBe('botSpeaking');

    vad.callbacks.onSpeechStart();
    vad.callbacks.onSpeechConfirmed();
    expect(player.stop).toHaveBeenCalled();
    expect(player.playing).toBe(false);
    expect(call.state()).toBe('userSpeaking');
    expect(vad.mode).toBe('listening');

    vad.callbacks.onSpeechEnd(new Float32Array(800));
    expect(call.state()).toBe('thinking');
    // The answer had arrived, so the new turn stands on its own.
    expect(host.turns[1].audio).toHaveLength(800);
  });

  it('ignores the bot’s own voice in the first moment of playback', async () => {
    await started();
    vad.say();
    await answered('Antwort.');
    vad.say();
    expect(player.volume).toBe(1);
    expect(call.state()).toBe('botSpeaking');
    expect(host.turns).toHaveLength(1);
  });

  it('takes the turn back when the caller goes on speaking, and sends both parts together', async () => {
    await started();
    vad.say(1000);
    vad.callbacks.onSpeechStart();
    vad.callbacks.onSpeechConfirmed();
    expect(host.turns[0].signal.aborted).toBe(true);
    vad.callbacks.onSpeechEnd(new Float32Array(500));
    expect(host.turns[1].audio).toHaveLength(1000 + 4800 + 500);
  });

  it('drops an answer that arrives after an interruption', async () => {
    await started();
    vad.say();
    const first = host.turns[0];
    vad.say();
    first.reply('Veraltet.');
    await vi.advanceTimersByTimeAsync(CALL_SETTINGS.fillerAfterMs - 100);
    expect(speech.speak).not.toHaveBeenCalledWith('Veraltet.', 'de', expect.anything());
    expect(player.played).toEqual([]);
  });

  it('says so when the answer cannot be read aloud', async () => {
    await started();
    speech.speak.mockRejectedValueOnce(new SpeechError('Vorlesen ist gerade nicht möglich.'));
    vad.say();
    await answered('Antwort.');
    expect(player.played).toEqual([`blob:${SAID_CANNOT_SPEAK}`]);
  });

  it('ends a turn on "Fertig" and after 30 seconds of speech', async () => {
    await started();
    call.endTurn();
    expect(vad.endTurn).not.toHaveBeenCalled(); // nobody is speaking
    vad.callbacks.onSpeechStart();
    vad.callbacks.onSpeechConfirmed();
    call.endTurn();
    expect(vad.endTurn).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(CALL_SETTINGS.maxTurnMs);
    expect(vad.endTurn).toHaveBeenCalledTimes(2);
  });

  it('hangs up: stops listening, speaking and the pending request', async () => {
    await started();
    vad.say();
    call.stop();
    expect(call.state()).toBe('off');
    expect(vad.destroy).toHaveBeenCalled();
    expect(host.turns[0].signal.aborted).toBe(true);
    await vi.advanceTimersByTimeAsync(CALL_SETTINGS.secondFillerAfterMs);
    expect(player.played).toEqual([]);
  });

  it('makes the audio while the answer is written, and reads it once it is complete', async () => {
    await started();
    vad.say();
    const turn = host.turns[0];
    turn.sentence('Die Franchise ist ein Jahresbetrag.');
    turn.sentence('Danach zahlen Sie zehn Prozent.');
    await flush();
    expect(speech.speak).toHaveBeenCalledWith('Die Franchise ist ein Jahresbetrag.', 'de', expect.anything());
    // The backend may still replace the answer: nothing is read yet.
    expect(call.state()).toBe('thinking');
    expect(player.played.filter((url) => !url.includes('Moment'))).toEqual([]);

    turn.reply('Die Franchise ist ein Jahresbetrag. Danach zahlen Sie zehn Prozent.', []);
    await flush();
    expect(call.state()).toBe('botSpeaking');
    expect(player.played.at(-1)).toBe('blob:Die Franchise ist ein Jahresbetrag.');
    player.end();
    await flush();
    expect(player.played.at(-1)).toBe('blob:Danach zahlen Sie zehn Prozent.');
    player.end();
    await flush();
    expect(call.state()).toBe('listening');
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:Danach zahlen Sie zehn Prozent.');
  });

  it('drops the sentences of a replaced answer unheard and reads the valid one', async () => {
    await started();
    vad.say();
    const turn = host.turns[0];
    turn.sentence('Die Franchise beträgt 4321 Franken.');
    await flush();
    turn.retract();
    turn.reply('Die Franchise ist ein fester Jahresbetrag.');
    await flush();
    expect(player.played.at(-1)).toBe('blob:Die Franchise ist ein fester Jahresbetrag.');
    expect(player.played).not.toContain('blob:Die Franchise beträgt 4321 Franken.');
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:Die Franchise beträgt 4321 Franken.');
  });

  it('keeps the answer when the caller speaks again after it began; the new words are a new turn', async () => {
    await started();
    vad.say();
    const turn = host.turns[0];
    turn.sentence('Erster Satz.');
    await flush();
    vad.say(800);
    expect(turn.signal.aborted).toBe(false);
    // The second turn stands on its own: the first was answered.
    expect(host.turns[1].audio).toHaveLength(800);
  });

  it('reads an answer that came without sentences as a whole', async () => {
    await started();
    vad.say();
    host.turns[0].reply('Entschuldigung, das hat nicht geklappt.', []);
    await flush();
    expect(player.played).toEqual(['blob:Entschuldigung, das hat nicht geklappt.']);
  });

  // --- Muted microphone ------------------------------------------------------------

  it('hears nothing while muted: talk in the background is no question', async () => {
    await started();
    call.setMuted(true);
    vad.callbacks.onLevel(0.8);
    expect(call.levels().every((level) => level === 0)).toBe(true);
    vad.say();
    expect(host.turns).toHaveLength(0);
    expect(call.state()).toBe('listening');

    // Unmuted: the caller is heard again.
    call.setMuted(false);
    vad.say();
    expect(host.turns).toHaveLength(1);
  });

  it('sends what was said until muting, as after a pause', async () => {
    await started();
    vad.callbacks.onSpeechStart();
    vad.callbacks.onSpeechConfirmed();
    call.setMuted(true);
    expect(vad.endTurn).toHaveBeenCalledTimes(1);
    // The detector hands over the speech so far.
    vad.callbacks.onSpeechEnd(new Float32Array(1600).fill(0.1));
    expect(host.turns).toHaveLength(1);
    expect(call.state()).toBe('thinking');
  });

  it('answers and reads a question asked before muting, without being interrupted', async () => {
    await started();
    vad.say();
    call.setMuted(true);
    await answered('Die Franchise beträgt 300 Franken.');
    // Someone talks in the background while the bot speaks: no barge-in.
    vad.callbacks.onSpeechStart();
    vad.callbacks.onSpeechConfirmed();
    expect(player.volume).toBe(1);
    expect(call.state()).toBe('botSpeaking');
    vad.callbacks.onSpeechEnd(new Float32Array(1600).fill(0.1));
    expect(host.turns).toHaveLength(1);
    player.end();
    await flush();
    expect(call.state()).toBe('listening');
    expect(call.muted()).toBe(true);
  });

  it('drops speech that began muted when unmuted, and hears the caller from then on', async () => {
    await started();
    call.setMuted(true);
    vad.callbacks.onSpeechStart(); // talk in the background, still going
    call.setMuted(false);
    expect(vad.endTurn).toHaveBeenCalledTimes(1);
    vad.callbacks.onSpeechEnd(new Float32Array(1600).fill(0.1)); // what endTurn hands over
    expect(host.turns).toHaveLength(0);
    vad.say();
    expect(host.turns).toHaveLength(1);
  });

  it('starts every call unmuted', async () => {
    await started();
    call.setMuted(true);
    call.stop();
    expect(call.muted()).toBe(false);
    call.setMuted(true); // no call: nothing to mute
    expect(call.muted()).toBe(false);
  });

  it('reports a missing microphone and stays off', async () => {
    vad.start.mockRejectedValueOnce(
      Object.assign(new Error('denied'), { name: 'NotAllowedError' }),
    );
    expect(await call.start(host)).toBe(false);
    expect(call.state()).toBe('off');
    expect(host.notice).toHaveBeenCalledWith('Kein Zugriff auf das Mikrofon');
  });
});
