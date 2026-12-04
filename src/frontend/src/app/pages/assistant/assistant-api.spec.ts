import { TestBed } from '@angular/core/testing';
import { I18n } from '../../i18n/i18n';
import { AssistantApi } from './assistant-api';

/** Answers POST /ask like the backend and records the form fields sent. */
function fakeBackend(answers: { text: string; type?: string; transcript?: string }[]) {
  const sent: Record<string, FormDataEntryValue>[] = [];
  const fetchMock = vi.fn(async (url: string, init: RequestInit) => {
    expect(url).toBe('/ask');
    expect(init.method).toBe('POST');
    sent.push(Object.fromEntries((init.body as FormData).entries()));
    const next = answers[sent.length - 1];
    return new Response(
      JSON.stringify({
        input_type: next.transcript ? 'audio' : 'text',
        transcript: next.transcript ? { text: next.transcript, language: 'de' } : null,
        answer: { text: next.text, type: next.type ?? 'answer', language: 'de', sources: [] },
        timings: {},
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } },
    );
  });
  vi.stubGlobal('fetch', fetchMock);
  return sent;
}

describe('AssistantApi', () => {
  let api: AssistantApi;

  beforeEach(() => {
    api = TestBed.inject(AssistantApi);
    // The interface language follows the device; the tests start in German.
    TestBed.inject(I18n).lang.set('de');
  });

  afterEach(() => vi.unstubAllGlobals());

  it('sends a typed question with language, session and an empty history', async () => {
    const sent = fakeBackend([{ text: 'Die Franchise ist ...' }]);
    const reply = await api.ask({ text: 'Was ist eine Franchise?' });
    expect(reply).toEqual({
      transcript: 'Was ist eine Franchise?',
      answer: 'Die Franchise ist ...',
      offerHotline: false,
    });
    expect(sent[0]['text']).toBe('Was ist eine Franchise?');
    expect(sent[0]['language']).toBe('de');
    expect(sent[0]['history']).toBe('[]');
    expect(sent[0]['session_id']).toMatch(/^[0-9a-f-]{36}$/);
  });

  it('sends the earlier turns with a follow-up, in the same session', async () => {
    const sent = fakeBackend([
      { text: 'Wie hoch ist Ihre Franchise?', type: 'clarify' },
      { text: 'Sie zahlen 370 Franken.' },
    ]);
    await api.ask({ text: 'Rechnung über 1000 Franken' });
    await api.ask({ text: '300' });
    expect(JSON.parse(sent[1]['history'] as string)).toEqual([
      { role: 'user', text: 'Rechnung über 1000 Franken' },
      { role: 'assistant', text: 'Wie hoch ist Ihre Franchise?' },
    ]);
    expect(sent[1]['session_id']).toBe(sent[0]['session_id']);
  });

  it('sends a recording as audio and shows what the backend understood', async () => {
    const sent = fakeBackend([{ text: 'Antwort', transcript: 'Was ist der Selbstbehalt?' }]);
    const reply = await api.ask({ audio: new Blob(['x'], { type: 'audio/webm' }) });
    expect(reply.transcript).toBe('Was ist der Selbstbehalt?');
    expect((sent[0]['audio'] as File).name).toBe('frage.webm');
    expect(sent[0]['text']).toBeUndefined();
  });

  it('asks in the interface language', async () => {
    TestBed.inject(I18n).lang.set('fr');
    const sent = fakeBackend([{ text: 'La franchise est ...' }]);
    await api.ask({ text: 'Qu’est-ce que la franchise?' });
    expect(sent[0]['language']).toBe('fr');
  });

  it('sends the first attached file as the document', async () => {
    const sent = fakeBackend([{ text: 'Sie zahlen 100 Franken.' }]);
    const bill = new File(['%PDF'], 'rechnung.pdf', { type: 'application/pdf' });
    const photo = new File(['jpg'], 'foto.jpg', { type: 'image/jpeg' });
    await api.ask({ text: 'Was muss ich zahlen?', files: [bill, photo] });
    expect((sent[0]['document'] as File).name).toBe('rechnung.pdf');
  });

  it('names a conversation turn frage.wav', async () => {
    const sent = fakeBackend([{ text: 'Antwort', transcript: 'Hallo' }]);
    await api.ask({ audio: new Blob(['RIFF'], { type: 'audio/wav' }) });
    expect((sent[0]['audio'] as File).name).toBe('frage.wav');
  });

  it('keeps an aborted question out of the history', async () => {
    const sent = fakeBackend([{ text: 'Erste' }, { text: 'Zweite' }]);
    const controller = new AbortController();
    controller.abort();
    vi.mocked(fetch).mockRejectedValueOnce(new DOMException('', 'AbortError'));
    await expect(api.ask({ text: 'Abgebrochen' }, controller.signal)).rejects.toThrow();
    await api.ask({ text: 'Neu' });
    expect(JSON.parse(sent[0]['history'] as string)).toEqual([]);
  });

  it('offers the hotline for a handover', async () => {
    fakeBackend([{ text: 'Lassen Sie sich beraten.', type: 'refer' }]);
    expect((await api.ask({ text: 'Halsschmerzen' })).offerHotline).toBe(true);
  });

  it('starts a new session without history after newConversation', async () => {
    const sent = fakeBackend([{ text: 'Eins' }, { text: 'Zwei' }]);
    await api.ask({ text: 'Erste Frage' });
    api.newConversation();
    await api.ask({ text: 'Neue Frage' });
    expect(sent[1]['history']).toBe('[]');
    expect(sent[1]['session_id']).not.toBe(sent[0]['session_id']);
  });

  it('fails when the backend answers with an error', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response('{"detail":"language model failed"}', { status: 502 })),
    );
    await expect(api.ask({ text: 'Frage' })).rejects.toThrow('502');
  });
});

/** A response body that arrives in the given pieces, as a stream does. */
function streamed(pieces: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      pieces.forEach((piece) => controller.enqueue(encoder.encode(piece)));
      controller.close();
    },
  });
}

const FINAL = {
  type: 'final',
  response: {
    input_type: 'audio',
    transcript: { text: 'Was ist die Franchise?' },
    answer: { text: 'Erster Satz. Zweiter Satz.', type: 'answer' },
    timings: {},
  },
};

describe('AssistantApi.askStream', () => {
  let api: AssistantApi;

  beforeEach(() => {
    api = TestBed.inject(AssistantApi);
    TestBed.inject(I18n).lang.set('de');
  });

  afterEach(() => vi.unstubAllGlobals());

  it('reports the transcript and each sentence as it arrives, lines split anywhere', async () => {
    const lines = [
      { type: 'transcript', transcript: { text: 'Was ist die Franchise?' } },
      { type: 'sentence', text: 'Erster Satz.' },
      { type: 'sentence', text: 'Zweiter Satz.' },
      FINAL,
    ]
      .map((line) => JSON.stringify(line) + '\n')
      .join('');
    const pieces = [lines.slice(0, 30), lines.slice(30, 95), lines.slice(95)];
    const fetchMock = vi.fn(
      async (_url: string, _init?: RequestInit) => new Response(streamed(pieces), { status: 200 }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const heard: string[] = [];
    const reply = await api.askStream(
      { audio: new Blob(['RIFF'], { type: 'audio/wav' }) },
      { transcript: (text) => heard.push(`T:${text}`), sentence: (text) => heard.push(text) },
    );
    expect(fetchMock.mock.calls[0][0]).toBe('/ask/stream');
    expect(heard).toEqual(['T:Was ist die Franchise?', 'Erster Satz.', 'Zweiter Satz.']);
    expect(reply).toEqual({
      transcript: 'Was ist die Franchise?',
      answer: 'Erster Satz. Zweiter Satz.',
      offerHotline: false,
    });

    // The finished turn is in the history of the next question.
    fetchMock.mockImplementationOnce(
      async () => new Response(streamed([JSON.stringify(FINAL)]), { status: 200 }),
    );
    await api.askStream({ text: 'Und?' }, { sentence: () => undefined });
    const form = fetchMock.mock.calls[1][1]!.body as FormData;
    expect(JSON.parse(form.get('history') as string)).toEqual([
      { role: 'user', text: 'Was ist die Franchise?' },
      { role: 'assistant', text: 'Erster Satz. Zweiter Satz.' },
    ]);
  });

  it('fails on an error event', async () => {
    const lines = [
      JSON.stringify({ type: 'sentence', text: 'Erster Satz.' }),
      JSON.stringify({ type: 'error', status: 502, detail: 'language model failed' }),
    ].join('\n');
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(streamed([lines]), { status: 200 })),
    );
    await expect(api.askStream({ text: 'Hallo' }, { sentence: () => undefined })).rejects.toThrow(
      'language model failed',
    );
  });

  it('falls back to /ask when the backend has no stream', async () => {
    const fetchMock = vi.fn(async (url: string) =>
      url === '/ask/stream'
        ? new Response('Not Found', { status: 404 })
        : new Response(JSON.stringify(FINAL.response), { status: 200 }),
    );
    vi.stubGlobal('fetch', fetchMock);
    const heard: string[] = [];
    const reply = await api.askStream({ text: 'Hallo' }, { sentence: (text) => heard.push(text) });
    expect(heard).toEqual(['Erster Satz. Zweiter Satz.']);
    expect(reply.answer).toBe('Erster Satz. Zweiter Satz.');
  });
});
