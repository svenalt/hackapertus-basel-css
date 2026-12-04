import { Component } from '@angular/core';

/**
 * The design's microphone drawing, in the colours of the parent: --mic-line (navy),
 * --mic-accent (cyan) and --mic-fill (white). A recording button turns them white.
 */
@Component({
  selector: 'app-mic-glyph',
  host: { 'aria-hidden': 'true' },
  template: `
    <svg viewBox="0 0 120 160" fill="none" stroke-linecap="round" stroke-linejoin="round">
      <rect class="body" x="34" y="8" width="52" height="88" rx="26" stroke-width="7"></rect>
      <path class="accent" d="M48 22v20M60 18v24M72 22v20" stroke-width="6"></path>
      <path d="M37 56h46M37 68h46" stroke-width="6"></path>
      <path d="M16 60v16a44 44 0 0 0 88 0V60" stroke-width="7"></path>
      <path d="M60 120v24M40 148h40" stroke-width="7"></path>
    </svg>
  `,
  styles: `
    :host {
      display: block;
      width: 36px;
      height: 48px;
    }
    svg {
      display: block;
      width: 100%;
      height: 100%;
      stroke: var(--mic-line, #00327d);
      transition: stroke 0.15s;
    }
    .body {
      fill: var(--mic-fill, #fff);
      transition: fill 0.15s;
    }
    .accent {
      stroke: var(--mic-accent, #00a4e0);
    }
  `,
})
export class MicGlyph {}
