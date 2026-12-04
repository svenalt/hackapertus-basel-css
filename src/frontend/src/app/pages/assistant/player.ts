import { Injectable, OnDestroy } from '@angular/core';

export type PlayResult = 'ended' | 'stopped' | 'failed';

/** A 0.1 s silent WAV: played in the tap that starts a call, it unlocks audio in Safari. */
const SILENCE =
  'data:audio/wav;base64,UklGRigAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQQAAAAAAAAA';

/** Plays one audio file at a time for the conversation; stop() ends it at once. */
@Injectable()
export class AudioPlayer implements OnDestroy {
  private audio?: HTMLAudioElement;
  private finish?: (result: PlayResult) => void;

  get playing(): boolean {
    return this.finish !== undefined;
  }

  /** Call synchronously inside the user's tap: later play() calls are then allowed. */
  unlock(): void {
    const audio = this.element();
    audio.src = SILENCE;
    void audio.play()?.catch(() => undefined);
  }

  /** Resolves when the file has played to the end, was stopped, or could not play. */
  play(url: string): Promise<PlayResult> {
    this.stop();
    const audio = this.element();
    audio.volume = 1;
    audio.src = url;
    return new Promise<PlayResult>((resolve) => {
      this.finish = (result) => {
        this.finish = undefined;
        audio.onended = audio.onerror = null;
        resolve(result);
      };
      audio.onended = () => this.finish?.('ended');
      audio.onerror = () => this.finish?.('failed');
      const started = audio.play();
      if (!started) this.finish?.('failed');
      else started.catch(() => this.finish?.('failed'));
    });
  }

  stop(): void {
    this.audio?.pause();
    this.finish?.('stopped');
  }

  setVolume(volume: number): void {
    if (this.audio) this.audio.volume = volume;
  }

  ngOnDestroy(): void {
    this.stop();
    this.audio?.removeAttribute('src');
  }

  private element(): HTMLAudioElement {
    return (this.audio ??= new Audio());
  }
}
