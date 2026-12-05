import { TestBed } from '@angular/core/testing';
import { I18n } from '../../i18n/i18n';
import { AssistantApi } from './assistant-api';

/** A POST /ask/stream response: the text arrives in these chunks, as the network cuts it. */
function streamOf(chunks: string[]): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { 'Content-Type': 'application/x-ndjson' } });
}

const line = (event: object) => JSON.stringify(event) + '\n';

/**
 * Answers POST /ask/stream like the backend and records the form fields sent. preview
 * holds the pieces of the text sent ahead of an answer.
 */
function fakeBackend(
  answers: {
    text: string;
    type?: string;
    transcript?: string;
    language?: string;
    sources?: object[];
    guardrails?: string[];
    next_step?: string | null;
    uncertainty?: string | null;
    preview?: string[];
    /** The question the backend answered, when it differs from what was sent. */
    question?: string;
  }[],
) {
  const sent: Record<string, FormDataEntryValue>[] & { forms?: FormData[] } = [];
  sent.forms = [];
  const fetchMock = vi.fn(async (url: string, init: RequestInit) => {
    expect(url).toBe('/ask/stream');
    expect(init.method).toBe('POST');
    sent.forms!.push(init.body as FormData);
    sent.push(Object.fromEntries((init.body as FormData).entries()));
    const next = answers[sent.length - 1];
    const transcript = next.transcript ? { text: next.transcript, language: 'de' } : null;
    return streamOf([
      ...(transcript ? [line({ event: 'transcript', transcript })] : []),
      ...(next.preview ?? []).map((text) => line({ event: 'text', text })),
      line({
        event: 'answer',
        response: {
          turn_id: `turn-${sent.length}`,
          input_type: transcript ? 'audio' : 'text',
          transcript,
          question: next.question ?? null,
          answer: {
            text: next.text,
            type: next.type ?? 'answer',
            language: next.language ?? 'de',
            sources: next.sources ?? [],
            guardrails: next.guardrails ?? [],
            next_step: next.next_step ?? null,
            uncertainty: next.uncertainty ?? null,
          },
          timings: {},
        },
      }),
    ]);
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
      language: 'de',
      turnId: 'turn-1',
      askDocument: false,
      question: 'Was ist eine Franchise?',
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

  it('keeps the question the backend answered for documents sent alone', async () => {
    const asked = 'Wie viel zahle ich bei der Rechnung, die ich geschickt habe?';
    const sent = fakeBackend([
      { text: 'Ich habe kein Dokument erhalten.', type: 'clarify', guardrails: ['missing_document'] },
      { text: 'Sie zahlen 30 Franken.', question: asked },
      { text: 'Gern.' },
    ]);
    const first = await api.ask({ text: asked });
    expect(first.askDocument).toBe(true);
    const file = new File(['%PDF'], 'rechnung.pdf', { type: 'application/pdf' });
    await api.ask({ text: '', files: [file] });
    await api.ask({ text: 'Danke' });
    expect(JSON.parse(sent[2]['history'] as string)).toEqual([
      { role: 'user', text: asked },
      { role: 'assistant', text: 'Ich habe kein Dokument erhalten.' },
      { role: 'user', text: asked },
      { role: 'assistant', text: 'Sie zahlen 30 Franken.' },
    ]);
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

  it('sends every attached file as a document, in order', async () => {
    const sent = fakeBackend([{ text: 'Sie zahlen 100 Franken.' }]);
    const bill = new File(['%PDF'], 'rechnung.pdf', { type: 'application/pdf' });
    const photo = new File(['jpg'], 'foto.jpg', { type: 'image/jpeg' });
    await api.ask({ text: 'Was muss ich zahlen?', files: [bill, photo] });
    const files = sent.forms![0].getAll('document') as File[];
    expect(files.map((f) => f.name)).toEqual(['rechnung.pdf', 'foto.jpg']);
  });

  it('names a conversation turn frage.wav', async () => {
    const sent = fakeBackend([{ text: 'Antwort', transcript: 'Hallo' }]);
    await api.ask({ audio: new Blob(['RIFF'], { type: 'audio/wav' }) });
    expect((sent[0]['audio'] as File).name).toBe('frage.wav');
  });

  it('asks for the short spoken format only in a call', async () => {
    const sent = fakeBackend([{ text: 'Kurz.' }, { text: 'Lang.' }]);
    await api.ask({ text: 'Am Telefon' }, {}, { spoken: true });
    await api.ask({ text: 'Im Chat' });
    expect(sent.map((fields) => fields['spoken'])).toEqual(['true', undefined]);
  });

  it('keeps an aborted question out of the history', async () => {
    const sent = fakeBackend([{ text: 'Erste' }, { text: 'Zweite' }]);
    const controller = new AbortController();
    controller.abort();
    vi.mocked(fetch).mockRejectedValueOnce(new DOMException('', 'AbortError'));
    await expect(
      api.ask({ text: 'Abgebrochen' }, {}, { signal: controller.signal }),
    ).rejects.toThrow();
    await api.ask({ text: 'Neu' });
    expect(JSON.parse(sent[0]['history'] as string)).toEqual([]);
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

  it('passes on the next step and the limits of an answer, when there are any', async () => {
    fakeBackend([
      {
        text: 'Sie zahlen 370 Franken.',
        next_step: 'Rechnung in der myCSS-App prüfen. ',
        uncertainty: 'Vereinfachtes Beispiel. Der Höchstbetrag gilt für Erwachsene.',
      },
      { text: 'Gern geschehen.', next_step: null, uncertainty: '  ' },
    ]);
    const bill = await api.ask({ text: 'Rechnung 1000, Franchise 300' });
    expect(bill.nextStep).toBe('Rechnung in der myCSS-App prüfen.');
    expect(bill.uncertainty).toBe('Vereinfachtes Beispiel. Der Höchstbetrag gilt für Erwachsene.');
    const thanks = await api.ask({ text: 'Danke' });
    expect(thanks.nextStep).toBeUndefined();
    expect(thanks.uncertainty).toBeUndefined();
  });

  it('offers the medical advice line for the medical handover only', async () => {
    fakeBackend([
      { text: 'Lassen Sie sich beraten.', type: 'refer', guardrails: ['medical_referral'] },
      {
        text: 'Wenden Sie sich an das Kundenservice-Center.',
        type: 'refer',
        guardrails: ['out_of_scope'],
      },
      { text: 'Wenden Sie sich an das Kundenservice-Center.', type: 'refer' },
    ]);
    expect((await api.ask({ text: 'Halsschmerzen' })).offerHotline).toBe(true);
    expect(
      (await api.ask({ text: 'Zahlt die Grundversicherung eine Zahnspange?' })).offerHotline,
    ).toBe(false);
    expect((await api.ask({ text: 'Was steht in meiner Police?' })).offerHotline).toBe(false);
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
      vi.fn(async () => new Response('{"detail":"send exactly one of ..."}', { status: 422 })),
    );
    await expect(api.ask({ text: 'Frage' })).rejects.toThrow('422');
  });

  it('tells the transcript and the sentences of the answer before the reply', async () => {
    fakeBackend([
      {
        text: 'Die Franchise ist ein Jahresbetrag. Danach folgt der Selbstbehalt. Quelle: BAG.',
        transcript: 'Was ist die Franchise?',
        preview: ['Die Franchise ist ein Jahresbetrag.', ' Danach folgt der Selbstbehalt.'],
      },
    ]);
    const heard: string[] = [];
    const reply = await api.ask(
      { audio: new Blob(['x'], { type: 'audio/webm' }) },
      {
        transcript: (text) => heard.push(`transcript: ${text}`),
        text: (piece) => heard.push(`text: ${piece}`),
      },
    );
    expect(heard).toEqual([
      'transcript: Was ist die Franchise?',
      'text: Die Franchise ist ein Jahresbetrag.',
      'text:  Danach folgt der Selbstbehalt.',
    ]);
    expect(reply.answer).toMatch(/Quelle: BAG\.$/);
  });

  it('keeps the answer for the history, not the preview a check replaced', async () => {
    const sent = fakeBackend([
      { text: 'Dazu wenden Sie sich an den Kundenservice.', preview: ['Die Franchise beträgt'] },
      { text: 'Gern.' },
    ]);
    await api.ask({ text: 'Was ist die Franchise?' });
    await api.ask({ text: 'Danke' });
    expect(JSON.parse(sent[1]['history'] as string)[1]).toEqual({
      role: 'assistant',
      text: 'Dazu wenden Sie sich an den Kundenservice.',
    });
  });

  it('reads events that the network cuts anywhere, also inside a character', async () => {
    const bytes = new TextEncoder().encode(
      line({ event: 'text', text: 'Prämie für Zürich.' }) +
        line({
          event: 'answer',
          response: {
            turn_id: 'turn-1',
            transcript: null,
            answer: { text: 'Prämie für Zürich. Quelle: BAG.', type: 'answer', language: 'de' },
          },
        }),
    );
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        for (let at = 0; at < bytes.length; at += 5) controller.enqueue(bytes.slice(at, at + 5));
        controller.close();
      },
    });
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(body, { status: 200 })),
    );
    const pieces: string[] = [];
    const reply = await api.ask({ text: 'Frage' }, { text: (piece) => pieces.push(piece) });
    expect(pieces).toEqual(['Prämie für Zürich.']);
    expect(reply.answer).toBe('Prämie für Zürich. Quelle: BAG.');
  });

  it('fails when a step fails after the response has begun', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        streamOf([
          line({ event: 'transcript', transcript: { text: 'Frage' } }),
          line({ event: 'error', status: 502, detail: 'language model failed: timeout' }),
        ]),
      ),
    );
    await expect(api.ask({ text: 'Frage' })).rejects.toThrow('502: language model failed');
  });

  it('fails when the response ends without an answer', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => streamOf([line({ event: 'text', text: 'Die Franchise' })])),
    );
    await expect(api.ask({ text: 'Frage' })).rejects.toThrow('without an answer');
    // Nothing of it is kept for the next question.
    const sent = fakeBackend([{ text: 'Antwort' }]);
    await api.ask({ text: 'Noch einmal' });
    expect(sent[0]['history']).toBe('[]');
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
    expect(sent[0]).not.toHaveProperty('question');
    expect(sent[0]).not.toHaveProperty('answer');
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

  it('sends the question and the answer only when the person shared them', async () => {
    const sent = fakeFeedback();
    await api.rate('turn-1', 'down', {
      reason: 'wrong',
      shared: { question: ' Was ist eine Franchise? ', answer: 'x'.repeat(4100) },
    });
    expect(sent).toEqual([
      {
        turn_id: 'turn-1',
        rating: 'down',
        reason: 'wrong',
        comment: null,
        question: 'Was ist eine Franchise?',
        answer: 'x'.repeat(4000),
      },
    ]);
  });

  it('fails when the backend does not take the rating', async () => {
    fakeFeedback(422);
    await expect(api.rate('turn-1', 'up')).rejects.toThrow('422');
  });
});

describe('AssistantApi, logged in', () => {
  let api: AssistantApi;

  beforeEach(() => {
    localStorage.setItem(
      'css.auth',
      JSON.stringify({ token: 'tok', user: { id: 1, first_name: 'Anna' } }),
    );
    api = TestBed.inject(AssistantApi);
    TestBed.inject(I18n).lang.set('de');
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  it('sends the token and the chat id instead of the history', async () => {
    const sent = fakeBackend([{ text: 'Eins' }, { text: 'Zwei' }]);
    await api.ask({ text: 'Erste Frage' });
    await api.ask({ text: 'Zweite Frage' });
    expect(sent[0]['chat_id']).toMatch(/^[0-9a-f-]{36}$/);
    expect(sent[1]['chat_id']).toBe(sent[0]['chat_id']);
    expect(sent[1]['history']).toBeUndefined();
    const init = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0][1] as RequestInit;
    expect(init.headers).toEqual({ Authorization: 'Bearer tok' });
  });

  it('sends stored documents by their id, along with the files', async () => {
    const sent = fakeBackend([{ text: 'Sie zahlen 80 Franken.' }]);
    const photo = new File(['jpg'], 'foto.jpg', { type: 'image/jpeg' });
    await api.ask({ text: 'Was muss ich zahlen?', documentIds: [8, 9], files: [photo] });
    expect(sent.forms![0].getAll('document_id')).toEqual(['8', '9']);
    expect((sent.forms![0].getAll('document') as File[]).map((f) => f.name)).toEqual(['foto.jpg']);
  });

  it('continues a stored chat under its id', async () => {
    const stored = [
      { id: 1, role: 'user', text: 'Frage', input_type: 'text', answer: null, documents: [] },
      { id: 2, role: 'assistant', text: 'Antwort', input_type: null, answer: { type: 'answer' }, documents: [] },
    ];
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify(stored), { status: 200 })),
    );
    expect(await api.openChat('chat-1')).toEqual(stored);
    expect((fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0][0]).toBe(
      '/chats/chat-1/messages',
    );

    const sent = fakeBackend([{ text: 'Weiter' }]);
    await api.ask({ text: 'Noch eine Frage' });
    expect(sent[0]['chat_id']).toBe('chat-1');
  });
});
