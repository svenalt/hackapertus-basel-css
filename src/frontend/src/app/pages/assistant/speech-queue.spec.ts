import { SpeechApi } from './speech-api';
import { QUEUE_SETTINGS, SpeechQueue, speechPieces } from './speech-queue';

/** TTS whose answers the test releases one by one, in any order. */
function slowSpeech() {
  const pending = new Map<
    string,
    { resolve: (blob: Blob) => void; reject: (error: Error) => void }
  >();
  const speak = vi.fn(
    (text: string, _language?: string, _signal?: AbortSignal) =>
      new Promise<Blob>((resolve, reject) => pending.set(text, { resolve, reject })),
  );
  return {
    speech: { speak } as unknown as SpeechApi,
    speak,
    finish: (text: string) =>
      pending.get(text)!.resolve(Object.assign(new Blob([text]), { label: text })),
    fail: (text: string) => pending.get(text)!.reject(new Error('TTS down')),
    /** Answers with a WAV of `seconds` of 24 kHz 16-bit mono audio. */
    finishWav: (text: string, seconds: number) =>
      pending.get(text)!.resolve(Object.assign(wav(seconds), { label: text })),
  };
}

function wav(seconds: number): Blob {
  const header = new DataView(new ArrayBuffer(44));
  header.setUint32(0, 0x52494646, false); // "RIFF"
  header.setUint32(28, 48000, true); // bytes per second
  return new Blob([header.buffer, new Uint8Array(Math.round(seconds * 48000))]);
}


describe('SpeechQueue', () => {
  beforeEach(() => {
    QUEUE_SETTINGS.sendGapMs = 0;
    vi.spyOn(URL, 'createObjectURL').mockImplementation(
      (blob) => `blob:${(blob as Blob & { label: string }).label}`,
    );
    vi.spyOn(URL, 'revokeObjectURL').mockReturnValue(undefined);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    QUEUE_SETTINGS.sendGapMs = 50;
  });

  it('asks TTS for each sentence at once and hands them out in order', async () => {
    const { speech, speak, finish } = slowSpeech();
    const queue = new SpeechQueue(speech, new AbortController().signal);
    queue.add('Eins.');
    queue.add('Zwei.');
    expect(speak).toHaveBeenCalledTimes(2); // the second is being made while the first plays

    finish('Zwei.');
    const first = queue.take();
    finish('Eins.');
    expect(await first).toEqual({ text: 'Eins.', url: 'blob:Eins.' });
    expect(await queue.take()).toEqual({ text: 'Zwei.', url: 'blob:Zwei.' });
  });

  it('waits for sentences still to come, and ends once closed', async () => {
    const { speech, finish } = slowSpeech();
    const queue = new SpeechQueue(speech, new AbortController().signal);
    const next = queue.take();
    queue.add('Später.');
    finish('Später.');
    expect((await next)?.text).toBe('Später.');
    const end = queue.take();
    queue.close();
    expect(await end).toBeNull();
  });

  it('hands out a sentence without audio when TTS fails', async () => {
    const { speech, fail } = slowSpeech();
    const queue = new SpeechQueue(speech, new AbortController().signal);
    queue.add('Kaputt.');
    fail('Kaputt.');
    expect(await queue.take()).toEqual({ text: 'Kaputt.', url: undefined });
  });

  it('drops everything on dispose and frees the audio', async () => {
    const { speech, finish } = slowSpeech();
    const queue = new SpeechQueue(speech, new AbortController().signal);
    queue.add('Eins.');
    finish('Eins.');
    await Promise.resolve();
    await Promise.resolve();
    const waiting = queue.take();
    queue.dispose();
    expect(await waiting).toBeNull();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:Eins.');
    queue.add('Danach.');
    expect(queue.size).toBe(1);
  });

  describe('ready()', () => {
    beforeEach(() => vi.useFakeTimers());
    afterEach(() => vi.useRealTimers());

    it('starts once the answer is complete when the voice is faster than speech', async () => {
      const { speech, finishWav } = slowSpeech();
      const queue = new SpeechQueue(speech, new AbortController().signal);
      queue.add('Ein Satz, der eine Weile dauert.');
      queue.add('Noch einer.');
      await vi.advanceTimersByTimeAsync(1000);
      finishWav('Ein Satz, der eine Weile dauert.', 3); // 1 s of work for 3 s of speech
      let ready = false;
      void queue.ready().then(() => (ready = true));
      await vi.advanceTimersByTimeAsync(0);
      expect(ready).toBe(false); // the backend may still replace the answer
      queue.close();
      await vi.advanceTimersByTimeAsync(0);
      expect(ready).toBe(true); // the second is not made yet, but will be in time
    });

    it('holds a slow voice until the rest will be made before its turn', async () => {
      const { speech, finishWav } = slowSpeech();
      const queue = new SpeechQueue(speech, new AbortController().signal);
      const second = 'Danach zahlen Sie zehn Prozent der Kosten selbst.'; // 49 characters
      queue.add('Die Franchise ist ein Jahresbetrag.');
      queue.add(second);
      let ready = false;
      void queue.ready().then(() => (ready = true));
      await vi.advanceTimersByTimeAsync(3000);
      finishWav('Die Franchise ist ein Jahresbetrag.', 2.5); // 3 s for 2.5 s: slower than speech
      await vi.advanceTimersByTimeAsync(0);
      expect(ready).toBe(false); // the answer is not complete
      queue.close();
      await vi.advanceTimersByTimeAsync(200);
      // Measured: 14 characters per second, 1.2 s of work per second of speech; the second
      // (49 characters, about 3.5 s) would come well after the first ends.
      expect(ready).toBe(false);

      await vi.advanceTimersByTimeAsync(2000);
      expect(ready).toBe(false);
      await vi.advanceTimersByTimeAsync(1500);
      expect(ready).toBe(true); // now it is expected before its turn
    });

    it('does not wait for a sentence that failed or on a dropped queue', async () => {
      const { speech, finishWav, fail } = slowSpeech();
      const queue = new SpeechQueue(speech, new AbortController().signal);
      queue.add('Eins.');
      queue.add('Zwei.');
      await vi.advanceTimersByTimeAsync(2000);
      finishWav('Eins.', 1);
      fail('Zwei.');
      queue.close();
      await vi.advanceTimersByTimeAsync(0);
      await expect(queue.ready()).resolves.toBeUndefined();

      const dropped = new SpeechQueue(speech, new AbortController().signal);
      dropped.add('Drei.');
      const waiting = dropped.ready();
      dropped.dispose();
      await expect(waiting).resolves.toBeUndefined();
    });
  });

  it('drops the sentences not handed out yet and cancels their TTS', async () => {
    const { speech, speak, finish } = slowSpeech();
    const queue = new SpeechQueue(speech, new AbortController().signal);
    queue.add('Alt.');
    queue.clear();
    expect(speak.mock.calls[0][2]!.aborted).toBe(true);
    queue.add('Neu.');
    finish('Alt.');
    finish('Neu.');
    expect(await queue.take()).toEqual({ text: 'Neu.', url: 'blob:Neu.' });
    await Promise.resolve();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:Alt.');
  });

  it('reads a long sentence in pieces cut after commas, as the TTS service does', () => {
    expect(
      speechPieces(
        'Grüezi! Die Franchise ist ein fester Jahresbetrag, den Sie zuerst selbst bezahlen, ' +
          'bevor die Krankenkasse Leistungen übernimmt.',
      ),
    ).toEqual([
      'Grüezi! Die Franchise ist ein fester Jahresbetrag,',
      'den Sie zuerst selbst bezahlen,',
      'bevor die Krankenkasse Leistungen übernimmt.',
    ]);
    expect(speechPieces('Ja, das geht.')).toEqual(['Ja, das geht.']);
  });

  it('sends the TTS requests one after another, so they arrive in order', async () => {
    QUEUE_SETTINGS.sendGapMs = 50;
    vi.useFakeTimers();
    try {
      const { speech, speak } = slowSpeech();
      const queue = new SpeechQueue(speech, new AbortController().signal);
      queue.add('Eins.');
      queue.add('Zwei.');
      expect(speak.mock.calls.map(([text]) => text)).toEqual(['Eins.']);
      await vi.advanceTimersByTimeAsync(50);
      expect(speak.mock.calls.map(([text]) => text)).toEqual(['Eins.', 'Zwei.']);
    } finally {
      vi.useRealTimers();
    }
  });
});
