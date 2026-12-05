import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { routes } from '../../app.routes';
import { I18n } from '../../i18n/i18n';
import { Auth } from '../../shared/auth';

const USER = {
  id: 1,
  insurance_number: '123.456.789',
  first_name: 'Anna',
  last_name: 'Muster',
  email: 'anna@example.ch',
  preferred_language: 'de',
};

/** Types into the field with this form control name. */
function fill(el: HTMLElement, name: string, value: string) {
  const input = el.querySelector<HTMLInputElement>(`input[formcontrolname="${name}"]`)!;
  input.value = value;
  input.dispatchEvent(new Event('input'));
}

describe('Settings', () => {
  let fetchMock: ReturnType<typeof vi.fn>;
  let reply: (url: string, init?: RequestInit) => Response;

  beforeEach(() => {
    localStorage.setItem('css.auth', JSON.stringify({ token: 'tok', user: USER }));
    reply = (url, init) => {
      if (url === '/me' && init?.method === 'PATCH')
        return new Response(JSON.stringify({ ...USER, ...JSON.parse(init.body as string) }));
      if (url === '/me/password') return new Response(null, { status: 204 });
      if (url === '/chats') return new Response('[]');
      return new Response('{}', { status: 404 });
    };
    fetchMock = vi.fn(async (url: string, init?: RequestInit) => reply(url, init));
    vi.stubGlobal('fetch', fetchMock);
    TestBed.configureTestingModule({ providers: [provideRouter(routes)] });
    TestBed.inject(I18n).lang.set('de');
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  async function settle(harness: RouterTestingHarness) {
    for (let i = 0; i < 5; i++) await new Promise((resolve) => setTimeout(resolve));
    await harness.fixture.whenStable();
    harness.detectChanges();
  }

  async function open() {
    const harness = await RouterTestingHarness.create('/einstellungen');
    return { harness, el: harness.routeNativeElement as HTMLElement };
  }

  it('is reached from the account page', async () => {
    const harness = await RouterTestingHarness.create('/konto');
    const link = (harness.routeNativeElement as HTMLElement).querySelector('a.settings');
    expect(link?.getAttribute('href')).toBe('/einstellungen');
  });

  it('shows name and insurance number, and the email to change', async () => {
    const { el } = await open();
    expect(el.querySelector('.name')?.textContent).toContain('Anna Muster');
    expect(el.querySelector('.number')?.textContent).toContain('123.456.789');
    expect(el.querySelector<HTMLInputElement>('input[formcontrolname="email"]')!.value).toBe('anna@example.ch');
  });

  it('saves a new email and keeps it for the logged-in user', async () => {
    const { harness, el } = await open();
    fill(el, 'email', 'neu@example.ch');
    harness.detectChanges();
    el.querySelector<HTMLButtonElement>('form.account button[type="submit"]')!.click();
    await settle(harness);
    const [url, init] = fetchMock.mock.calls.find(([u]) => u === '/me')!;
    expect(url).toBe('/me');
    expect(init.method).toBe('PATCH');
    expect(JSON.parse(init.body)).toEqual({ email: 'neu@example.ch', preferred_language: 'de' });
    expect(init.headers.Authorization).toBe('Bearer tok');
    expect(TestBed.inject(Auth).user()?.email).toBe('neu@example.ch');
    expect(JSON.parse(localStorage.getItem('css.auth')!).user.email).toBe('neu@example.ch');
  });

  it('says when the email belongs to another account', async () => {
    reply = () => new Response(JSON.stringify({ detail: 'email already registered' }), { status: 409 });
    const { harness, el } = await open();
    fill(el, 'email', 'bob@example.ch');
    harness.detectChanges();
    el.querySelector<HTMLButtonElement>('form.account button[type="submit"]')!.click();
    await settle(harness);
    expect(el.querySelector('.error')?.textContent).toContain('schon ein Konto');
    expect(TestBed.inject(Auth).user()?.email).toBe('anna@example.ch');
  });

  it('changes the password with the current one', async () => {
    const { harness, el } = await open();
    fill(el, 'current', 'alt-passwort');
    fill(el, 'newPassword', 'neues-passwort');
    fill(el, 'repeat', 'neues-passwort');
    el.querySelector<HTMLButtonElement>('form.password button[type="submit"]')!.click();
    await settle(harness);
    const [, init] = fetchMock.mock.calls.find(([u]) => u === '/me/password')!;
    expect(JSON.parse(init.body)).toEqual({ current_password: 'alt-passwort', new_password: 'neues-passwort' });
    expect(el.querySelector<HTMLInputElement>('input[formcontrolname="current"]')!.value).toBe('');
  });

  it('says when the current password is wrong, and stays logged in', async () => {
    reply = () => new Response(JSON.stringify({ detail: 'current password is wrong' }), { status: 403 });
    const { harness, el } = await open();
    fill(el, 'current', 'falsch-123');
    fill(el, 'newPassword', 'neues-passwort');
    fill(el, 'repeat', 'neues-passwort');
    el.querySelector<HTMLButtonElement>('form.password button[type="submit"]')!.click();
    await settle(harness);
    expect(el.querySelector('.error')?.textContent).toContain('aktuelle Passwort ist falsch');
    expect(TestBed.inject(Auth).loggedIn()).toBe(true);
  });

  it('sends nothing when the new passwords differ', async () => {
    const { harness, el } = await open();
    fill(el, 'current', 'alt-passwort');
    fill(el, 'newPassword', 'neues-passwort');
    fill(el, 'repeat', 'anderes-passwort');
    el.querySelector<HTMLButtonElement>('form.password button[type="submit"]')!.click();
    await settle(harness);
    expect(fetchMock.mock.calls.some(([u]) => u === '/me/password')).toBe(false);
    expect(el.querySelector('.mismatch')?.textContent).toContain('stimmen nicht überein');
  });

  it('asks logged-out users to log in first', async () => {
    localStorage.clear();
    await RouterTestingHarness.create('/einstellungen');
    expect(TestBed.inject(Router).url).toBe('/login?weiter=%2Feinstellungen');
  });
});
