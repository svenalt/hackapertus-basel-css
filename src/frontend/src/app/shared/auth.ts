import { computed, inject, Injectable, signal } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { I18n } from '../i18n/i18n';
import { API_URL } from './api-url';

export type Language = 'de' | 'fr' | 'it' | 'en';

/** The logged-in user, as GET /me returns it (src/backend/auth.py). */
export interface User {
  id: number;
  insurance_number: string;
  first_name: string;
  last_name: string;
  email: string;
  preferred_language: Language;
}

export interface Registration {
  insurance_number: string;
  first_name: string;
  last_name: string;
  email: string;
  preferred_language: Language;
  password: string;
}

/** A failed request, with the backend's status code. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

const STORAGE_KEY = 'css.auth';

interface Stored {
  token: string;
  user: User;
}

/**
 * Login with insurance number and password (src/backend/auth.py). The token stays in
 * localStorage, so a reload keeps the user logged in until it expires; a 401 from the
 * backend logs out.
 */
@Injectable({ providedIn: 'root' })
export class Auth {
  private readonly apiUrl = inject(API_URL);
  private readonly i18n = inject(I18n);
  private readonly stored = signal<Stored | null>(readStored());

  readonly user = computed(() => this.stored()?.user ?? null);
  readonly loggedIn = computed(() => this.stored() !== null);

  constructor() {
    this.i18n.setAccountLanguage(this.user()?.preferred_language);
  }

  async login(insuranceNumber: string, password: string): Promise<void> {
    const form = new URLSearchParams({ username: insuranceNumber.trim(), password });
    this.save(await this.post('/auth/login', form));
  }

  async register(registration: Registration): Promise<void> {
    this.save(
      await this.post('/auth/register', JSON.stringify(registration), {
        'Content-Type': 'application/json',
      }),
    );
  }

  /** Changes the email or the preferred language (PATCH /me); keeps the updated user. */
  async updateAccount(change: Partial<Pick<User, 'email' | 'preferred_language'>>): Promise<void> {
    const response = await this.fetch('/me', {
      method: 'PATCH',
      body: JSON.stringify(change),
      headers: { 'Content-Type': 'application/json' },
    });
    const user = (await response.json()) as User;
    const stored = this.stored();
    if (stored) this.save({ ...stored, user });
  }

  /** A new password (POST /me/password); 403 when the current one is wrong. */
  async changePassword(currentPassword: string, newPassword: string): Promise<void> {
    await this.fetch('/me/password', {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      headers: { 'Content-Type': 'application/json' },
    });
  }

  logout(): void {
    localStorage.removeItem(STORAGE_KEY);
    this.setStored(null);
  }

  /** The Authorization header when logged in, else nothing. */
  headers(): Record<string, string> {
    const token = this.stored()?.token;
    return token ? { Authorization: `Bearer ${token}` } : {};
  }

  /** fetch() to the backend with the token; logs out on 401 and throws on any error. */
  async fetch(path: string, init: RequestInit = {}): Promise<Response> {
    const response = await fetch(`${this.apiUrl}${path}`, {
      ...init,
      headers: { ...this.headers(), ...(init.headers as Record<string, string> | undefined) },
    });
    if (response.status === 401 && this.loggedIn()) this.logout();
    if (!response.ok) throw new ApiError(response.status, await detail(response));
    return response;
  }

  private async post(path: string, body: BodyInit, headers: Record<string, string> = {}) {
    const response = await fetch(`${this.apiUrl}${path}`, { method: 'POST', body, headers });
    if (!response.ok) throw new ApiError(response.status, await detail(response));
    const { access_token, user } = (await response.json()) as { access_token: string; user: User };
    return { token: access_token, user };
  }

  private save(stored: Stored): void {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(stored));
    this.setStored(stored);
  }

  /** The app speaks the user's preferred language while logged in (i18n.ts). */
  private setStored(stored: Stored | null): void {
    this.stored.set(stored);
    this.i18n.setAccountLanguage(stored?.user.preferred_language);
  }
}

function readStored(): Stored | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Stored) : null;
  } catch {
    return null;
  }
}

async function detail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    return typeof body.detail === 'string' ? body.detail : `HTTP ${response.status}`;
  } catch {
    return `HTTP ${response.status}`;
  }
}

/** Pages for logged-in users: without a login, go to the login page first. */
export const requireLogin: CanActivateFn = (_route, state) => {
  const auth = inject(Auth);
  return auth.loggedIn()
    ? true
    : inject(Router).createUrlTree(['/login'], { queryParams: { weiter: state.url } });
};

/** Starts a browser download of a document the user owns. */
export async function downloadDocument(auth: Auth, id: number, filename: string): Promise<void> {
  const blob = await (await auth.fetch(`/documents/${id}/file`)).blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
