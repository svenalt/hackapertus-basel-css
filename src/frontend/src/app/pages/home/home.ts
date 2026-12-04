import { Component, inject } from '@angular/core';
import { MatBottomSheet } from '@angular/material/bottom-sheet';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatSnackBar } from '@angular/material/snack-bar';
import { Router } from '@angular/router';
import { ContactSheet } from '../../shared/contact-sheet/contact-sheet';

export interface Tile {
  icon: string;
  label: string;
}

/** Logged-in overview of an insurance app. No customer data yet: tiles are placeholders. */
@Component({
  selector: 'app-home',
  imports: [MatButtonModule, MatIconModule],
  templateUrl: './home.html',
  styleUrl: './home.scss',
})
export class Home {
  private readonly router = inject(Router);
  private readonly snackBar = inject(MatSnackBar);
  private readonly bottomSheet = inject(MatBottomSheet);

  protected readonly userName = 'Lea Beispiel';

  protected readonly tiles: Tile[] = [
    { icon: 'upload_file', label: 'Rechnung einreichen' },
    { icon: 'receipt_long', label: 'Leistungs\u00ADabrechnungen' },
    { icon: 'badge', label: 'Versicherungs\u00ADkarte' },
    { icon: 'folder', label: 'Dokumente' },
    { icon: 'shield', label: 'Meine Versicherung' },
    { icon: 'savings', label: 'Franchise & Selbstbehalt' },
  ];

  protected readonly navItems: Tile[] = [
    { icon: 'home', label: 'Übersicht' },
    { icon: 'receipt_long', label: 'Rechnungen' },
    { icon: 'mic', label: 'Assistent' },
    { icon: 'support_agent', label: 'Kontakt' },
  ];

  notAvailable(label: string): void {
    this.snackBar.open(`${label}: im Prototyp noch nicht verfügbar`, 'OK', { duration: 3000 });
  }

  openContact(): void {
    this.bottomSheet.open(ContactSheet);
  }

  onNav(item: Tile): void {
    if (item.label === 'Übersicht') return;
    if (item.label === 'Kontakt') this.openContact();
    else this.notAvailable(item.label);
  }

  logout(): void {
    void this.router.navigate(['/']);
  }
}
