import { Component, computed, inject, OnInit } from '@angular/core';
import { MatBottomSheet } from '@angular/material/bottom-sheet';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatSelectModule } from '@angular/material/select';
import { Router, RouterLink } from '@angular/router';
import { I18n, Lang } from '../../i18n/i18n';
import { Auth } from '../../shared/auth';
import { assistantEntry, openHelpSheet } from '../../shared/help-sheet/help-sheet';
import { LANGUAGE_NAMES } from '../settings/settings';

/** The CSS privacy statement (it covers cookies too): German, else English. */
export const PRIVACY_URL = {
  de: 'https://www.css.ch/de/ueber-css/story/unternehmen/css-gruppe/datenschutz.html',
  other: 'https://www.css.ch/en/about-css/who-we-are/company/css-group/privacy-policy.html',
} as const;

/** Login screen of the myCSS app: login, registration, the interface language, and help with the assistant Salus. */
@Component({
  selector: 'app-welcome',
  imports: [MatButtonModule, MatIconModule, MatSelectModule, RouterLink],
  templateUrl: './welcome.html',
  styleUrl: './welcome.scss',
})
export class Welcome implements OnInit {
  private readonly bottomSheet = inject(MatBottomSheet);
  private readonly auth = inject(Auth);
  private readonly router = inject(Router);
  private readonly i18n = inject(I18n);
  protected readonly t = this.i18n.t;
  protected readonly lang = this.i18n.lang;
  /** The languages the app has, each in its own name. */
  protected readonly languages = Object.entries(LANGUAGE_NAMES) as [Lang, string][];
  protected readonly privacyUrl = computed(() =>
    this.i18n.lang() === 'de' ? PRIVACY_URL.de : PRIVACY_URL.other,
  );
  /** Back from the assistant, which was opened from the help sheet. */
  private readonly returning =
    this.router.currentNavigation()?.previousNavigation?.finalUrl?.toString() === '/assistent' &&
    assistantEntry.fromSheet;

  ngOnInit(): void {
    // Back from the assistant: the sheet is already there, without sliding in again.
    if (this.returning) openHelpSheet(this.bottomSheet, this.t, { animate: false });
  }

  login(): void {
    // Already logged in: straight to the account.
    void this.router.navigateByUrl(this.auth.loggedIn() ? '/konto' : '/login');
  }

  /** Switches the interface language; it holds while logged out, the account's applies after login. */
  setLang(lang: Lang): void {
    this.i18n.choose(lang);
  }

  openHelp(): void {
    openHelpSheet(this.bottomSheet, this.t);
  }
}
