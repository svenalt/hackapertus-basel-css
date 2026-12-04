import { Component, inject, OnInit } from '@angular/core';
import { MatBottomSheet } from '@angular/material/bottom-sheet';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatSnackBar } from '@angular/material/snack-bar';
import { Router } from '@angular/router';
import { I18n } from '../../i18n/i18n';
import { assistantEntry, openHelpSheet } from '../../shared/help-sheet/help-sheet';
import { showToast } from '../../shared/toast';

/** Login screen of the myCSS app. Login itself is not part of the prototype. */
@Component({
  selector: 'app-welcome',
  imports: [MatButtonModule, MatIconModule],
  templateUrl: './welcome.html',
  styleUrl: './welcome.scss',
})
export class Welcome implements OnInit {
  private readonly bottomSheet = inject(MatBottomSheet);
  private readonly snackBar = inject(MatSnackBar);
  protected readonly t = inject(I18n).t;
  /** Back from the assistant, which was opened from the help sheet. */
  private readonly returning =
    inject(Router).currentNavigation()?.previousNavigation?.finalUrl?.toString() === '/assistent' &&
    assistantEntry.fromSheet;

  ngOnInit(): void {
    // Back from the assistant: the sheet is already there, without sliding in again.
    if (this.returning) openHelpSheet(this.bottomSheet, this.t, { animate: false });
  }

  login(): void {
    showToast(this.snackBar, this.t('welcome.loginUnavailable'));
  }

  openHelp(): void {
    openHelpSheet(this.bottomSheet, this.t);
  }
}
