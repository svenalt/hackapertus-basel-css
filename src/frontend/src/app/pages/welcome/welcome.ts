import { Component, inject } from '@angular/core';
import { MatBottomSheet } from '@angular/material/bottom-sheet';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { Router } from '@angular/router';
import { ContactSheet } from '../../shared/contact-sheet/contact-sheet';

/** Start screen modelled on the myCSS login screen. Login is simulated: no credentials. */
@Component({
  selector: 'app-welcome',
  imports: [MatButtonModule, MatIconModule],
  templateUrl: './welcome.html',
  styleUrl: './welcome.scss',
})
export class Welcome {
  private readonly router = inject(Router);
  private readonly bottomSheet = inject(MatBottomSheet);

  login(): void {
    void this.router.navigate(['/home']);
  }

  openHelp(): void {
    this.bottomSheet.open(ContactSheet);
  }
}
