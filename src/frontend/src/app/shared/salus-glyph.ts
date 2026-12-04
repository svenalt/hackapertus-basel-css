import { Component } from '@angular/core';

/**
 * Salus, the assistant: a person from the waist up, one arm raised, waving. Drawn in
 * --salus-line (navy) on --salus-fill (white).
 */
@Component({
  selector: 'app-salus-glyph',
  host: { 'aria-hidden': 'true' },
  template: `
    <svg viewBox="0 0 120 120" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="4.5">
      <!-- Torso, with the right arm raised in one curve to the hand. -->
      <path
        class="fill"
        d="M7 112V69A11 11 0 0 1 18 58H50C60 58 66 52 68 44L74 25A7.5 7.5 0 0 1 88.5 28.5L73 66C70 73 61 75 61 84V112A3 3 0 0 1 58 115H10A3 3 0 0 1 7 112Z"
      ></path>
      <!-- The other arm, resting along the torso. -->
      <path d="M19 92V115"></path>
      <circle class="fill" cx="39" cy="35" r="17"></circle>
    </svg>
  `,
  styles: `
    :host {
      display: block;
      width: 48px;
      height: 48px;
    }
    svg {
      display: block;
      width: 100%;
      height: 100%;
      overflow: visible;
      stroke: var(--salus-line, #00327d);
    }
    .fill {
      fill: var(--salus-fill, #fff);
    }
  `,
})
export class SalusGlyph {}
