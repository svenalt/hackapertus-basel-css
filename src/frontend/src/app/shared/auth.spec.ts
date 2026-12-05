import { TestBed } from '@angular/core/testing';
import { provideRouter, Router, UrlTree } from '@angular/router';
import { ApiError, Auth, requireLogin } from './auth';

const USER = {
  id: 1,
  insurance_number: '123.456.789',
  first_name: 'Anna',
  last_name: 'Demo',
  email: 'anna@example.ch',
  preferred_language: 'de',
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('Auth', () => {
  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({ providers: [provideRouter([])] });
  });

  afterEach(() => vi.unstubAllGlobals());

  it('logs in with insurance number and password and keeps the token', async () => {
    const fetchMock = vi.fn(async () => json({ access_token: 'tok', token_type: 'bearer', user: USER }));
    vi.stubGlobal('fetch', fetchMock);
    const auth = TestBed.inject(Auth);

    await auth.login(' 123.456.789 ', 'geheim-123');

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('/auth/login');
    const form = init.body as URLSearchParams;
    expect(form.get('username')).toBe('123.456.789');
    expect(form.get('password')).toBe('geheim-123');
    expect(auth.loggedIn()).toBe(true);
    expect(auth.user()?.first_name).toBe('Anna');
    expect(auth.headers()).toEqual({ Authorization: 'Bearer tok' });
    expect(JSON.parse(localStorage.getItem('css.auth')!).token).toBe('tok');
  });

  it('throws an ApiError with the status on a failed login', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => json({ detail: 'wrong insurance number or password' }, 401)));
    const auth = TestBed.inject(Auth);
    await expect(auth.login('1', 'x')).rejects.toMatchObject({ status: 401 });
    expect(auth.loggedIn()).toBe(false);
  });

  it('registers with a JSON body and is logged in afterwards', async () => {
    const fetchMock = vi.fn(async () => json({ access_token: 'tok', user: USER }, 201));
    vi.stubGlobal('fetch', fetchMock);
    const auth = TestBed.inject(Auth);

    await auth.register({
      insurance_number: '123.456.789',
      first_name: 'Anna',
      last_name: 'Demo',
      email: 'anna@example.ch',
      preferred_language: 'it',
      password: 'geheim-123',
    });

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('/auth/register');
    expect(JSON.parse(init.body as string).preferred_language).toBe('it');
    expect(auth.loggedIn()).toBe(true);
  });

  it('logs out when the backend no longer accepts the token', async () => {
    localStorage.setItem('css.auth', JSON.stringify({ token: 'old', user: USER }));
    vi.stubGlobal('fetch', vi.fn(async () => json({ detail: 'invalid or expired token' }, 401)));
    const auth = TestBed.inject(Auth);
    expect(auth.loggedIn()).toBe(true);

    await expect(auth.fetch('/chats')).rejects.toBeInstanceOf(ApiError);
    expect(auth.loggedIn()).toBe(false);
    expect(localStorage.getItem('css.auth')).toBeNull();
  });

  it('sends the token with fetch', async () => {
    localStorage.setItem('css.auth', JSON.stringify({ token: 'tok', user: USER }));
    const fetchMock = vi.fn(async () => json([]));
    vi.stubGlobal('fetch', fetchMock);
    await TestBed.inject(Auth).fetch('/chats');
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(init.headers).toEqual({ Authorization: 'Bearer tok' });
  });

  it('sends logged-out users to the login page, with the page they wanted', () => {
    const result = TestBed.runInInjectionContext(() =>
      requireLogin({} as never, { url: '/dokumente' } as never),
    ) as UrlTree;
    expect(TestBed.inject(Router).serializeUrl(result)).toBe('/login?weiter=%2Fdokumente');
  });

  it('lets logged-in users through', () => {
    localStorage.setItem('css.auth', JSON.stringify({ token: 'tok', user: USER }));
    const result = TestBed.runInInjectionContext(() =>
      requireLogin({} as never, { url: '/konto' } as never),
    );
    expect(result).toBe(true);
  });
});
