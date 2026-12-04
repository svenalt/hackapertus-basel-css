import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { routes } from '../../app.routes';
import { AssistantApi, Question, Reply } from './assistant-api';
import { formatDuration, toBars } from './recorder';

class FakeApi {
  newConversation = vi.fn();
  ask = vi.fn(async (question: Question): Promise<Reply> => ({
    transcript: 'text' in question ? question.text : 'gesprochen',
    answer: 'Eine Antwort.',
    offerHotline: false,
  }));
}

describe('Assistant', () => {
  let api: FakeApi;

  beforeEach(() => {
    api = new FakeApi();
    TestBed.configureTestingModule({
      providers: [provideRouter(routes), { provide: AssistantApi, useValue: api }],
    });
  });

  async function open() {
    const harness = await RouterTestingHarness.create('/assistent');
    return { harness, el: harness.routeNativeElement as HTMLElement };
  }

  it('starts a new backend conversation each time the chat opens', async () => {
    await open();
    expect(api.newConversation).toHaveBeenCalledTimes(1);
  });

  it('starts voice first: big microphone, question, and a way to type instead', async () => {
    const { el } = await open();
    expect(el.querySelector('h1')?.textContent).toContain('KI-Assistent');
    expect(el.querySelector('.big-mic')).not.toBeNull();
    expect(el.querySelector('.status h2')?.textContent).toContain('Wie kann ich helfen?');
    expect(el.querySelector('.stage-foot')?.textContent).toContain('Lieber schreiben');
  });

  it('switches to text input and sends a typed question', async () => {
    const { harness, el } = await open();
    el.querySelector<HTMLButtonElement>('.stage-foot button')!.click();
    await harness.fixture.whenStable();
    expect(el.querySelector('.big-mic')).toBeNull();
    expect(el.querySelector('.empty h2')?.textContent).toContain('Wie kann ich helfen?');

    const input = el.querySelector<HTMLInputElement>('#ka-draft')!;
    input.value = 'Was ist eine Franchise?';
    input.dispatchEvent(new Event('input'));
    await harness.fixture.whenStable();
    el.querySelector<HTMLButtonElement>('button.send')!.click();
    await harness.fixture.whenStable();

    expect(api.ask).toHaveBeenCalledWith({ text: 'Was ist eine Franchise?' });
    expect(el.querySelector('.user-text')?.textContent).toContain('Was ist eine Franchise?');
    await vi.waitFor(() => {
      harness.fixture.detectChanges();
      expect(el.querySelector('.ai .bubble.bot p')?.textContent).toContain('Eine Antwort.');
    });
  });

  async function switchToText(harness: RouterTestingHarness, el: HTMLElement) {
    el.querySelector<HTMLButtonElement>('.stage-foot button')!.click();
    await harness.fixture.whenStable();
    expect(el.querySelector('#ka-draft')).not.toBeNull();
  }

  it('goes back from text input to the voice start, without leaving', async () => {
    const { harness, el } = await open();
    await switchToText(harness, el);
    el.querySelector<HTMLButtonElement>('button.back')!.click();
    await vi.waitFor(async () => {
      await harness.fixture.whenStable();
      expect(el.querySelector('.big-mic')).not.toBeNull();
    });
    expect(TestBed.inject(Router).url).toBe('/assistent');
  });

  it('turns a browser back press in text input into a step back', async () => {
    const { harness, el } = await open();
    await switchToText(harness, el);
    const left = await TestBed.inject(Router).navigateByUrl('/');
    expect(left).toBe(false);
    await vi.waitFor(async () => {
      await harness.fixture.whenStable();
      expect(el.querySelector('.big-mic')).not.toBeNull();
    });
  });

  it('leaves to the login screen when there is nothing to step back from', async () => {
    const { harness, el } = await open();
    el.querySelector<HTMLButtonElement>('button.back')!.click();
    await harness.fixture.whenStable();
    expect(TestBed.inject(Router).url).toBe('/');
  });
});

describe('recorder helpers', () => {
  it('formats durations as m:ss', () => {
    expect(formatDuration(9_400)).toBe('0:09');
    expect(formatDuration(83_000)).toBe('1:23');
  });

  it('scales loudness to bar heights, the loudest reaching the maximum', () => {
    const bars = toBars([0, 0.5, 1, 0.5], 4, 4, 32);
    expect(bars).toEqual([4, 18, 32, 18]);
    expect(toBars([], 3, 5, 30)).toEqual([5, 5, 5]);
  });
});
