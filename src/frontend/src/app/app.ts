import { Component, inject } from '@angular/core';
import { MatIconRegistry } from '@angular/material/icon';
import { RouterOutlet } from '@angular/router';

@Component({
  imports: [RouterOutlet],
  selector: 'app-root',
  styleUrl: './app.scss',
  templateUrl: './app.html',
})
export class App {
  constructor() {
    // index.html loads the Material Symbols font; make <mat-icon> use it by default.
    inject(MatIconRegistry).setDefaultFontSetClass('material-symbols-outlined');
  }
}
