// AudioWorklet: microphone float32 at the device rate -> 16 kHz mono PCM16 little-endian, 20 ms frames
// (320 samples = 640 bytes). Also reports a loudness level per frame for local barge-in detection.
/* global sampleRate, registerProcessor, AudioWorkletProcessor */
const TARGET_RATE = 16000;
const FRAME = 320;

class Pcm16Downsampler extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / TARGET_RATE;
    this.pos = 0; // fractional read position in the input stream
    this.carry = new Float32Array(0);
    this.out = new Int16Array(FRAME);
    this.n = 0;
    this.sumSq = 0;
  }

  process(inputs) {
    const input = inputs[0];
    if (!input || input.length === 0 || !input[0]) return true;
    // mix down to mono
    const ch0 = input[0];
    let mono = ch0;
    if (input.length > 1) {
      mono = new Float32Array(ch0.length);
      for (let c = 0; c < input.length; c++) {
        const ch = input[c];
        for (let i = 0; i < ch.length; i++) mono[i] += ch[i] / input.length;
      }
    }
    // prepend leftover samples from the previous block
    const buf = new Float32Array(this.carry.length + mono.length);
    buf.set(this.carry, 0);
    buf.set(mono, this.carry.length);

    // average the input samples that fall in each output sample (simple low-pass + decimation)
    while (this.pos + this.ratio <= buf.length) {
      const start = Math.floor(this.pos);
      const end = Math.floor(this.pos + this.ratio);
      let acc = 0;
      let cnt = 0;
      for (let i = start; i < end; i++) {
        acc += buf[i];
        cnt++;
      }
      const s = Math.max(-1, Math.min(1, cnt ? acc / cnt : buf[start]));
      this.sumSq += s * s;
      this.out[this.n++] = s < 0 ? s * 0x8000 : s * 0x7fff;
      this.pos += this.ratio;
      if (this.n === FRAME) {
        const frame = this.out.slice(0); // Int16Array, little-endian on all browser platforms
        const rms = Math.sqrt(this.sumSq / FRAME);
        this.port.postMessage({ pcm: frame.buffer, rms }, [frame.buffer]);
        this.n = 0;
        this.sumSq = 0;
      }
    }
    const used = Math.floor(this.pos);
    this.carry = buf.slice(used);
    this.pos -= used;
    return true;
  }
}

registerProcessor("pcm16-downsampler", Pcm16Downsampler);
