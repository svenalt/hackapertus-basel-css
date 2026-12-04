import { downsample, ENERGY_SETTINGS, Endpointer, EndpointEvent } from './energy-vad';

const FRAME_MS = 32;
const quiet = () => new Float32Array(512).fill(0.002);
const loud = () => new Float32Array(512).fill(0.1);

/** Feeds `ms` of quiet or loud frames and returns the event types. */
function feed(endpointer: Endpointer, frame: () => Float32Array, ms: number): EndpointEvent[] {
  const events: EndpointEvent[] = [];
  for (let t = 0; t < ms; t += FRAME_MS) events.push(...endpointer.feed(frame(), FRAME_MS));
  return events;
}
const types = (events: EndpointEvent[]) => events.map((e) => e.type);

describe('Endpointer', () => {
  it('reports start, confirmation and the end of a turn after the pause', () => {
    const endpointer = new Endpointer();
    expect(feed(endpointer, quiet, 1000)).toEqual([]);
    expect(types(feed(endpointer, loud, 640))).toEqual(['start', 'confirmed']);
    expect(feed(endpointer, quiet, ENERGY_SETTINGS.redemptionMs - 100)).toEqual([]); // a short pause to think
    const end = feed(endpointer, quiet, 200);
    expect(types(end)).toEqual(['end']);
    const audio = (end[0] as { audio: Float32Array }).audio;
    // The speech plus up to 300 ms before it plus the pause.
    expect(audio.length).toBeGreaterThan(640 * 16);
    expect(audio[0]).toBeCloseTo(0.002);
  });

  it('calls a short noise a misfire', () => {
    const endpointer = new Endpointer();
    feed(endpointer, quiet, 500);
    expect(types([...feed(endpointer, loud, 96), ...feed(endpointer, quiet, 1000)])).toEqual([
      'start',
      'misfire',
    ]);
  });

  it('needs louder speech while the bot speaks', () => {
    const endpointer = new Endpointer();
    endpointer.mode = 'botSpeaking';
    const medium = () => new Float32Array(512).fill(0.03); // level 0.12
    feed(endpointer, quiet, 500);
    expect(feed(endpointer, medium, 640)).toEqual([]);
    endpointer.mode = 'listening';
    expect(types(feed(endpointer, medium, 640))).toEqual(['start', 'confirmed']);
  });

  it('ends the turn at once on flush, and does nothing without speech', () => {
    const endpointer = new Endpointer();
    expect(endpointer.flush()).toEqual([]);
    feed(endpointer, loud, 96);
    expect(types(endpointer.flush())).toEqual(['confirmed', 'end']);
  });

  it('downsamples 48 kHz to 16 kHz', () => {
    expect(downsample(new Float32Array(4800).fill(0.5), 48000)).toHaveLength(1600);
  });
});
