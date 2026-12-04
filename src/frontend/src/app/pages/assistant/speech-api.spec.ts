import { TestBed } from '@angular/core/testing';
import { SpeechApi, SpeechError } from './speech-api';

describe('SpeechApi', () => {
  let api: SpeechApi;

  beforeEach(() => {
    api = TestBed.inject(SpeechApi);
  });

  afterEach(() => vi.unstubAllGlobals());

  it('posts text and language to /speak and returns the audio', async () => {
    const fetchMock = vi.fn(
      async (_url: string, _init: RequestInit) =>
        new Response(new Blob(['RIFF']), { status: 200, headers: { 'Content-Type': 'audio/wav' } }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const audio = await api.speak('Die Franchise ist ...', 'de');

    expect(audio.type).toBe('audio/wav');
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/speak');
    expect(init.method).toBe('POST');
    expect(Object.fromEntries((init.body as FormData).entries())).toEqual({
      text: 'Die Franchise ist ...',
      language: 'de',
    });
  });

  it('passes an abort on as it is, without a message for the chat', async () => {
    const abort = new DOMException('', 'AbortError');
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(abort));
    const controller = new AbortController();
    controller.abort();
    await expect(api.speak('Hallo', 'de', controller.signal)).rejects.toBe(abort);
  });

  it('says when the voice is still starting', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response('{}', { status: 503, headers: { 'Retry-After': '60' } })),
    );
    await expect(api.speak('Hallo')).rejects.toMatchObject({ warmingUp: true });
  });

  it('fails with a message when the service is down or broken', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response('{}', { status: 502 })),
    );
    await expect(api.speak('Hallo')).rejects.toBeInstanceOf(SpeechError);

    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('Failed to fetch');
      }),
    );
    await expect(api.speak('Hallo')).rejects.toMatchObject({ warmingUp: false });
  });
});
