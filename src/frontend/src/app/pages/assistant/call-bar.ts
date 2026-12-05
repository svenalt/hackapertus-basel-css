import { Component, computed, inject, input, output } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatRippleModule } from '@angular/material/core';
import { I18n } from '../../i18n/i18n';
import { CallState } from './conversation';

/**
 * In place of the composer during a call: who is speaking, "Fertig", mute and "Auflegen".
 * "Fertig" and mute are hidden for now (showDone, showMute); they still work when shown.
 */
@Component({
  selector: 'app-call-bar',
  imports: [MatButtonModule, MatIconModule, MatRippleModule],
  template: `
    <div class="inner">
      <div class="orb" [class]="state()" aria-hidden="true">
        @for (b of bars(); track $index) {
          <span [style.height.px]="b"></span>
        }
      </div>
      <div class="status" aria-live="polite">
        <strong>{{ status()[0] }}</strong>
        <span>{{ status()[1] }}</span>
      </div>
      @if (showDone && state() === 'userSpeaking') {
        <button mat-stroked-button class="ka-pill done pop" (click)="done.emit()">
          {{ t('call.done') }}
        </button>
      }
      @if (showMute) {
        <button
          class="ka-round mute"
          matRipple
          [class.is-on]="muted()"
          [attr.aria-label]="t(muted() ? 'call.unmute' : 'call.mute')"
          [attr.aria-pressed]="muted()"
          (click)="mute.emit()"
        >
          <mat-icon>{{ muted() ? 'mic_off' : 'mic' }}</mat-icon>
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
  /** Hidden: Conversation.setMuted still works. */
  protected readonly showMute = false;

  protected readonly t = inject(I18n).t;
  protected readonly status = computed(() => {
    const state = this.state();
    return state === 'off'
      ? ['', '']
      : [this.t(`call.${state}` as const), this.t(`call.${state}.sub` as const)];
  });
  /** The last 5 loudness values as bar heights; the bot's turn pulses on its own (scss). */
  protected readonly bars = computed(() =>
    this.levels()
      .slice(-5)
      .map((level) => Math.round(6 + Math.min(1, level * 1.6) * 22)),
  );
}
