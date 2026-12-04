import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { routes } from '../../app.routes';
import { I18n } from '../../i18n/i18n';

const CHATS = [
  { id: 'c1', title: 'Was ist die Franchise?', language: 'de', created_at: '2026-12-04T10:00:00Z', updated_at: '2026-12-04T10:05:00Z' },
  { id: 'c2', title: 'Rechnung vom Arzt', language: 'de', created_at: '2026-12-03T10:00:00Z', updated_at: '2026-12-03T10:05:00Z' },
];

describe('Account and documents', () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    localStorage.setItem(
      'css.auth',
      JSON.stringify({ token: 'tok', user: { id: 1, first_name: 'Anna', insurance_number: '123.456.789' } }),
    );
    fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url === '/chats') return new Response(JSON.stringify(CHATS));
      if (url === '/chats/c1' && init?.method === 'DELETE') return new Response(null, { status: 204 });
      if (url === '/documents')
        return new Response(
          JSON.stringify([
            {
              id: 7,
              filename: 'rechnung.pdf',
              content_type: 'application/pdf',
              size_bytes: 2048,
              chat_id: 'c2',
              chat_title: 'Rechnung vom Arzt',
              created_at: '2026-12-03T10:00:00Z',
            },
          ]),
        );
      return new Response('{}', { status: 404 });
    });
    vi.stubGlobal('fetch', fetchMock);
    TestBed.configureTestingModule({ providers: [provideRouter(routes)] });
    TestBed.inject(I18n).lang.set('de');
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  /** Lets the page's fetch calls finish, then renders. */
  async function settle(harness: RouterTestingHarness) {
    for (let i = 0; i < 5; i++) await new Promise((resolve) => setTimeout(resolve));
    await harness.fixture.whenStable();
    harness.detectChanges();
  }

  async function open(url: string) {
    const harness = await RouterTestingHarness.create(url);
    await settle(harness);
    return { harness, el: harness.routeNativeElement as HTMLElement };
  }

  it('greets the user and lists the chats, each linking to the assistant', async () => {
    const { el } = await open('/konto');
    expect(el.querySelector('.hello')?.textContent).toContain('Hallo Anna');
    const links = [...el.querySelectorAll<HTMLAnchorElement>('.chats a.text')];
    expect(links.map((a) => a.querySelector('.title')?.textContent?.trim())).toEqual([
      'Was ist die Franchise?',
      'Rechnung vom Arzt',
    ]);
    expect(links[0].getAttribute('href')).toBe('/assistent?chat=c1');
  });

  it('deletes a chat after confirming', async () => {
    vi.stubGlobal('confirm', vi.fn(() => true));
    const { harness, el } = await open('/konto');
    el.querySelector<HTMLButtonElement>('.chats .delete')!.click();
    await settle(harness);
    expect(fetchMock).toHaveBeenCalledWith('/chats/c1', expect.objectContaining({ method: 'DELETE' }));
    expect(el.querySelectorAll('.chats li')).toHaveLength(1);
  });

  it('logs out and returns to the welcome screen', async () => {
    const { harness, el } = await open('/konto');
    el.querySelector<HTMLButtonElement>('.logout')!.click();
    await harness.fixture.whenStable();
    expect(localStorage.getItem('css.auth')).toBeNull();
    expect(TestBed.inject(Router).url).toBe('/');
  });

  it('lists the documents with a link to their chat', async () => {
    const { el } = await open('/dokumente');
    expect(el.querySelector('.documents .title')?.textContent).toContain('rechnung.pdf');
    expect(el.querySelector('.chat-link')?.getAttribute('href')).toBe('/assistent?chat=c2');
  });

  it('asks logged-out users to log in first', async () => {
    localStorage.clear();
    await RouterTestingHarness.create('/dokumente');
    expect(TestBed.inject(Router).url).toBe('/login?weiter=%2Fdokumente');
  });
});
