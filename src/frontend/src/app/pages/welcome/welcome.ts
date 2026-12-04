import { Component, inject, OnInit } from '@angular/core';
import { MatBottomSheet } from '@angular/material/bottom-sheet';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { Router, RouterLink } from '@angular/router';
import { Auth } from '../../shared/auth';
import { openHelpSheet } from '../../shared/help-sheet/help-sheet';

/** Login screen of the myCSS app: login, registration, and help with the KI-Assistent. */
@Component({
  selector: 'app-welcome',
  imports: [MatButtonModule, MatIconModule, RouterLink],
  templateUrl: './welcome.html',
  styleUrl: './welcome.scss',
})
export class Welcome implements OnInit {
  private readonly bottomSheet = inject(MatBottomSheet);
  private readonly auth = inject(Auth);
  private readonly router = inject(Router);
  /** Back from the assistant, which was opened from the help sheet. */
  private readonly returning =
    this.router.currentNavigation()?.previousNavigation?.finalUrl?.toString() === '/assistent';

  ngOnInit(): void {
    // Back from the assistant: the sheet is already there, without sliding in again.
    if (this.returning) openHelpSheet(this.bottomSheet, { animate: false });
  }

  login(): void {
    // Already logged in: straight to the account.
    void this.router.navigateByUrl(this.auth.loggedIn() ? '/konto' : '/login');
  }

  openHelp(): void {
    openHelpSheet(this.bottomSheet);
  }
}
