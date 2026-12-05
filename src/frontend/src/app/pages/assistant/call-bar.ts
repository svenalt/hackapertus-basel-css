import {
  Component,
  DestroyRef,
  ElementRef,
  afterNextRender,
  computed,
  inject,
  input,
  output,
  signal,
  viewChild,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatRippleModule } from '@angular/material/core';
import { I18n } from '../../i18n/i18n';
import { CallState } from './conversation';

/**
 * In place of the composer during a call: the microphone (tap to mute), who is speaking,
 * "Fertig" and "Auflegen". The microphone pulses blue while it records and is grey and
 * crossed out while muted. "Fertig" is hidden for now (showDone); it still works when shown.
 */
@Component({
  selector: 'app-call-bar',
  imports: [MatButtonModule, MatIconModule, MatRippleModule],
  template: `
    <div class="sizer" [style.height.px]="height()" [class.animate]="animate()">
    <div class="inner" #inner>
      <button
        class="ka-round mic"
        matRipple
        [class]="state()"
        [class.is-muted]="muted()"
        [style.--level]="level()"
        [attr.aria-label]="t(muted() ? 'call.unmute' : 'call.mute')"
        [attr.aria-pressed]="muted()"
        (click)="mute.emit()"
      >
        <mat-icon>{{ muted() ? 'mic_off' : 'mic' }}</mat-icon>
      </button>
      <div class="status" aria-live="polite">
        <strong>{{ status()[0] }}</strong>
        <span>{{ status()[1] }}</span>
      </div>
      @if (showDone && state() === 'userSpeaking') {
        <button mat-stroked-button class="ka-pill done pop" (click)="done.emit()">
          {{ t('call.done') }}
        </button>
      }
      <button
        class="ka-round hang-up"
        matRipple
        [attr.aria-label]="t('call.hangUp')"
        (click)="hangUp.emit()"
      >
        <mat-icon>call_end</mat-icon>
      </button>
    </div>
    </div>
  `,
  styleUrl: './call-bar.scss',
})
export class CallBar {
  readonly state = input.required<CallState>();
  readonly levels = input<number[]>([]);
  /** The microphone is muted (Conversation.muted). */
  readonly muted = input(false);
  readonly hangUp = output<void>();
  /** Tapped the mute button: mute, or unmute. */
  readonly mute = output<void>();
  readonly done = output<void>();

  /** Hidden: the call ends a turn on a pause, or after 30 seconds of speech. */
  protected readonly showDone = false;

  protected readonly t = inject(I18n).t;

  /**
   * The height of the content, measured, so that a change (the status on one line or two)
   * is animated: CSS cannot animate to height auto in every browser yet.
   */
  protected readonly height = signal<number | null>(null);
  /** Only after the first measurement, so the bar does not grow from 0 when it appears. */
  protected readonly animate = signal(false);
  private readonly inner = viewChild.required<ElementRef<HTMLElement>>('inner');

  constructor() {
    const destroyRef = inject(DestroyRef);
    afterNextRender(() => {
      if (typeof ResizeObserver === 'undefined') return;
      const observer = new ResizeObserver(([entry]) => {
        this.height.set(entry.borderBoxSize?.[0]?.blockSize ?? entry.target.clientHeight);
        if (!this.animate()) requestAnimationFrame(() => this.animate.set(true));
      });
      observer.observe(this.inner().nativeElement);
      destroyRef.onDestroy(() => observer.disconnect());
    });
  }
  protected readonly status = computed(() => {
    const state = this.state();
    if (state === 'off') return ['', ''];
    if (this.muted()) return [this.t('call.muted'), this.t('call.muted.sub')];
    return [this.t(`call.${state}` as const), this.t(`call.${state}.sub` as const)];
  });
  /** The latest loudness, 0..1: the ring inside the microphone grows with the voice. */
  protected readonly level = computed(() =>
    this.muted() ? 0 : Math.min(1, (this.levels().at(-1) ?? 0) * 1.6),
  );
}
