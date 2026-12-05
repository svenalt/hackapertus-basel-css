import { Injectable } from '@angular/core';

/** Moments the user feels (vibration) and hears (a short tone). */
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

/**
 * Confirms recording and sending without the assistant speaking: a short vibration
 * (phones that support it; not iPhones) and a soft tone. There is no switch in the app:
 * the device decides, so the tone is silent when the phone is muted or its volume is down.
 */
@Injectable({ providedIn: 'root' })
export class Cues {
  private context?: AudioContext;

  play(cue: Cue): void {
    try {
      navigator.vibrate?.(VIBRATION[cue]);
    } catch {
      // Vibration blocked (no user gesture yet, or a frame without permission).
    }
    const tone = TONE[cue];
    if (tone) this.tone(tone);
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

