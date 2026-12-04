import { Injectable, signal } from '@angular/core';

/** Moments the user feels (vibration) and, if switched on, hears (a short tone). */
export type Cue = 'start' | 'stop' | 'send' | 'problem';

const VIBRATION: Record<Cue, number | number[]> = {
  start: 25,
  stop: [15, 60, 15],
  send: 12,
  problem: [40, 80, 40],
};

/** Tone frequencies in Hz: rising for start, falling for stop. No tone for send. */
const TONE: Partial<Record<Cue, number[]>> = {
  start: [523, 784],
  stop: [784, 523],
  problem: [330, 330],
};

const SOUND_KEY = 'ka-sound';

/**
 * Confirms recording and sending without the assistant speaking: a short vibration
 * (phones that support it; not iPhones) and an optional soft tone, off by default.
 * The setting is kept on this device.
 */
@Injectable({ providedIn: 'root' })
export class Cues {
  readonly sound = signal(readSound());
  private context?: AudioContext;

  toggleSound(): void {
    this.sound.update((on) => !on);
    writeSound(this.sound());
    if (this.sound()) this.play('start');
  }

  play(cue: Cue): void {
    try {
      navigator.vibrate?.(VIBRATION[cue]);
    } catch {
      // Vibration blocked (no user gesture yet, or a frame without permission).
    }
    const tone = TONE[cue];
    if (this.sound() && tone) this.tone(tone);
  }

  /** Two soft sine notes of 70 ms each. */
  private tone(frequencies: number[]): void {
    try {
      const context = (this.context ??= new AudioContext());
      void context.resume();
      let at = context.currentTime + 0.01;
      for (const frequency of frequencies) {
        const oscillator = context.createOscillator();
        const gain = context.createGain();
        oscillator.type = 'sine';
        oscillator.frequency.value = frequency;
        gain.gain.setValueAtTime(0, at);
        gain.gain.linearRampToValueAtTime(0.08, at + 0.012);
        gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.07);
        oscillator.connect(gain).connect(context.destination);
        oscillator.start(at);
        oscillator.stop(at + 0.08);
        at += 0.085;
      }
    } catch {
      // No Web Audio: the vibration has to do.
    }
  }
}

function readSound(): boolean {
  try {
    return localStorage.getItem(SOUND_KEY) === 'on';
  } catch {
    return false;
  }
}

function writeSound(on: boolean): void {
  try {
    if (on) localStorage.setItem(SOUND_KEY, 'on');
    else localStorage.removeItem(SOUND_KEY);
  } catch {
    // Storage blocked: the choice lasts until the page reloads.
  }
}
