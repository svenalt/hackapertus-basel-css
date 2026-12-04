import { Component } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';

/** "Wir sind für Sie da" contact sheet, opened from the help button. */
@Component({
  selector: 'app-contact-sheet',
  imports: [MatIconModule],
  template: `
    <h2>Wir sind für Sie da</h2>
    <a class="row" href="tel:0844277277">
      <span>
        <strong>Kundenservice-Center</strong> <small>(Mo–Fr 8 bis 18 Uhr)</small>
        <span class="number">0844 277 277</span>
      </span>
      <mat-icon>chevron_right</mat-icon>
    </a>
    <a class="row" href="tel:+41582777777">
      <span>
        <strong>24/7 medizinischer Rat</strong>
        <span class="number">+41 58 277 77 77</span>
      </span>
      <mat-icon>chevron_right</mat-icon>
    </a>
  `,
  styles: `
    :host { display: block; color: var(--app-navy); }
    h2 { margin: 8px 0 16px; font-weight: 400; font-size: 20px; }
    .row {
      display: flex; align-items: center; justify-content: space-between;
      padding: 16px 0; border-top: 1px solid #e3e6ee;
      color: inherit; text-decoration: none;
    }
    strong { font-weight: 500; }
    small { color: var(--app-navy-soft); }
    .number { display: block; margin-top: 4px; color: var(--app-navy-soft); }
  `,
})
export class ContactSheet {}
