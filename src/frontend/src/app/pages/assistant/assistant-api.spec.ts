import { TestBed } from '@angular/core/testing';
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
