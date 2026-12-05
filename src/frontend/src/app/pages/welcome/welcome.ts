import { LanguageSwitch } from '../../shared/language-switch/language-switch';
import { Component, inject, OnInit } from '@angular/core';
import { MatBottomSheet } from '@angular/material/bottom-sheet';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { Router, RouterLink } from '@angular/router';
import { I18n } from '../../i18n/i18n';
import { Auth } from '../../shared/auth';
import { assistantEntry, openHelpSheet } from '../../shared/help-sheet/help-sheet';

/** Login screen of the myCSS app: login, registration, and help with the KI-Assistent. */
@Component({
  selector: 'app-welcome',
  imports: [LanguageSwitch, MatButtonModule, MatIconModule, RouterLink],
  templateUrl: './welcome.html',
  styleUrl: './welcome.scss',
})
export class Welcome implements OnInit {
  private readonly bottomSheet = inject(MatBottomSheet);
  private readonly auth = inject(Auth);
  private readonly router = inject(Router);
  protected readonly t = inject(I18n).t;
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

  openHelp(): void {
    openHelpSheet(this.bottomSheet, this.t);
  }
}
