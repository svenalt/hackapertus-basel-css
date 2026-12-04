import { TestBed } from '@angular/core/testing';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Recorder, STOP_TIMEOUT_MS } from './recorder';

/** A recorder whose audio system has failed: stop() never leads to a stop event. */
class SilentMediaRecorder {
  state = 'inactive';
  mimeType = 'audio/mp4';
  ondataavailable: ((event: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  onerror: (() => void) | null = null;
  start(): void {
    this.state = 'recording';
    this.ondataavailable?.({ data: new Blob(['a']) });
  }
  stop(): void {
    this.state = 'inactive';
  }
}

class FakeAudioContext {
  createAnalyser() {
    return { fftSize: 0, getByteTimeDomainData: (s: Uint8Array) => s.fill(128) };
  }
  createMediaStreamSource() {
    return { connect: () => undefined };
  }
  close() {
    return Promise.resolve();
  }
}

describe('Recorder', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal('MediaRecorder', SilentMediaRecorder);
    vi.stubGlobal('AudioContext', FakeAudioContext);
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: async () => ({ getTracks: () => [{ stop: () => undefined }] }) },
    });
    TestBed.configureTestingModule({ providers: [Recorder] });
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it('still stops when the recorder never reports that it stopped', async () => {
    const recorder = TestBed.inject(Recorder);
    await recorder.start();
    let done = false;
    const result = recorder.stop().then((recording) => {
      done = true;
      return recording;
    });
    await vi.advanceTimersByTimeAsync(STOP_TIMEOUT_MS - 100);
    expect(done).toBe(false);
    await vi.advanceTimersByTimeAsync(200);
    const recording = await result;
    expect(recording?.blob.size).toBe(1);
  });
});
