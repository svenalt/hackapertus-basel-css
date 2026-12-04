import { SpeechApi } from './speech-api';
import { SpeechQueue } from './speech-queue';

/** TTS whose answers the test releases one by one, in any order. */
function slowSpeech() {
  const pending = new Map<
    string,
    { resolve: (blob: Blob) => void; reject: (error: Error) => void }
  >();
  const speak = vi.fn(
    (text: string) =>
      new Promise<Blob>((resolve, reject) => pending.set(text, { resolve, reject })),
  );
  return {
    speech: { speak } as unknown as SpeechApi,
    speak,
    finish: (text: string) =>
      pending.get(text)!.resolve(Object.assign(new Blob([text]), { label: text })),
    fail: (text: string) => pending.get(text)!.reject(new Error('TTS down')),
  };
}

describe('SpeechQueue', () => {
  beforeEach(() => {
    vi.spyOn(URL, 'createObjectURL').mockImplementation(
      (blob) => `blob:${(blob as Blob & { label: string }).label}`,
    );
    vi.spyOn(URL, 'revokeObjectURL').mockReturnValue(undefined);
  });

  afterEach(() => vi.restoreAllMocks());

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
});
