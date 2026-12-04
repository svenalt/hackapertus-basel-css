import { TestBed } from '@angular/core/testing';
import { I18n } from '../../i18n/i18n';
import { AssistantApi } from './assistant-api';

/** Answers POST /ask like the backend and records the form fields sent. */
function fakeBackend(
  answers: {
    text: string;
    type?: string;
    transcript?: string;
    language?: string;
    sources?: object[];
  }[],
) {
  const sent: Record<string, FormDataEntryValue>[] = [];
  const fetchMock = vi.fn(async (url: string, init: RequestInit) => {
    expect(url).toBe('/ask');
    expect(init.method).toBe('POST');
    sent.push(Object.fromEntries((init.body as FormData).entries()));
    const next = answers[sent.length - 1];
    return new Response(
      JSON.stringify({
        turn_id: `turn-${sent.length}`,
        input_type: next.transcript ? 'audio' : 'text',
        transcript: next.transcript ? { text: next.transcript, language: 'de' } : null,
        answer: {
          text: next.text,
          type: next.type ?? 'answer',
          language: next.language ?? 'de',
          sources: next.sources ?? [],
        },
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
      sources: [],
      offerHotline: false,
      turnId: 'turn-1',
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

  it('links each page an answer rests on once, with who publishes it', async () => {
    const bag = 'https://www.bag.admin.ch/de/krankenversicherung-praemien-und-kostenbeteiligung';
    const css =
      'https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/kostenbeteiligung.html';
    fakeBackend([
      {
        text: 'Zuerst die Franchise. Quellen: Bundesamt für Gesundheit und CSS.',
        sources: [
          {
            id: 'franchise',
            title: 'Franchise (KVG Art. 64)',
            topic: 'Franchise',
            publisher: 'Bundesamt für Gesundheit',
            url: bag,
          },
          {
            id: 'selbstbehalt',
            title: 'Selbstbehalt (KVG Art. 64)',
            topic: 'Selbstbehalt',
            publisher: 'Bundesamt für Gesundheit',
            url: bag,
          },
          {
            id: 'css-kostenbeteiligung',
            title: 'Kostenbeteiligung (CSS)',
            topic: 'Kostenbeteiligung bei der CSS',
            publisher: null,
            url: css,
          },
          { id: 'ohne-seite', title: 'Ohne Seite', publisher: 'Niemand', url: null },
          { id: 'kein-link', title: 'Kein Link', publisher: 'Niemand', url: 'javascript:alert(1)' },
        ],
      },
    ]);
    expect((await api.ask({ text: 'Was zahle ich zuerst?' })).sources).toEqual([
      // Cited for two entries, so neither topic stands for the link.
      { url: bag, publisher: 'Bundesamt für Gesundheit', topic: null },
      { url: css, publisher: 'css.ch', topic: 'Kostenbeteiligung bei der CSS' },
    ]);
  });

  it('leaves out the German topic of a source below an answer in another language', async () => {
    const url = 'https://www.bag.admin.ch/fr/assurance-maladie-franchises-a-option';
    fakeBackend([
      {
        text: 'La franchise ...',
        language: 'fr',
        sources: [
          {
            title: 'Wählbare Franchisen (BAG)',
            topic: 'Wählbare Franchisen',
            publisher: 'Office fédéral de la santé publique',
            url,
          },
        ],
      },
    ]);
    expect((await api.ask({ text: 'Quelles franchises ?' })).sources).toEqual([
      { url, publisher: 'Office fédéral de la santé publique', topic: null },
    ]);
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

  /** Answers POST /feedback with status and records the JSON bodies sent. */
  function fakeFeedback(status = 204) {
    const sent: unknown[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init: RequestInit) => {
        expect(url).toBe('/feedback');
        expect(init.method).toBe('POST');
        expect(init.headers).toEqual({ 'Content-Type': 'application/json' });
        sent.push(JSON.parse(init.body as string));
        return new Response(null, { status });
      }),
    );
    return sent;
  }

  it('sends a rating of an answer by its turn id', async () => {
    const sent = fakeFeedback();
    await api.rate('turn-1', 'up');
    expect(sent).toEqual([{ turn_id: 'turn-1', rating: 'up', reason: null, comment: null }]);
  });

  it('sends the reason and the comment with a rating down', async () => {
    const sent = fakeFeedback();
    await api.rate('turn-1', 'down', { reason: 'wrong', comment: '  Der Betrag stimmt nicht. ' });
    await api.rate('turn-1', 'down', { comment: '   ' });
    expect(sent).toEqual([
      { turn_id: 'turn-1', rating: 'down', reason: 'wrong', comment: 'Der Betrag stimmt nicht.' },
      { turn_id: 'turn-1', rating: 'down', reason: null, comment: null },
    ]);
  });

  it('fails when the backend does not take the rating', async () => {
    fakeFeedback(422);
    await expect(api.rate('turn-1', 'up')).rejects.toThrow('422');
  });
});
