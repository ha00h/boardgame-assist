/**
 * 다크 판타지 테이블탑 RPG용 Web Audio API 배경음악(BGM) 엔진.
 * - 외부 MP3나 저작권 걱정 없이 브라우저 내장 Web Audio API로 5가지 상황별 음악을 생성
 * - 상황(scene)별 자동 전환:
 *   1) lobby         : 여관·모험 준비 (D 도리안 · 잔잔한 하프 & 따뜻한 드론)
 *   2) hero_turn     : 전장·영웅들의 차례 (D 마이너 · 긴장감 있는 현악 & 팀파니 펄스)
 *   3) overlord_turn : 어둠의 군주 차례 (D 프리지안 · 불길한 저음 드론 & 무거운 북소리)
 *   4) victory       : 원정대 승리 (D 메이저 · 밝고 웅장한 승리 팡파르 & 하프)
 *   5) defeat        : 어둠의 군주 승리 (D 마이너 · 무겁고 어두운 종지 여운)
 * - TTS 낭독 시 자동 볼륨 낮춤(Ducking) 지원
 */

export type BgmScene = "lobby" | "hero_turn" | "overlord_turn" | "victory" | "defeat";

interface SceneConfig {
  bpm: number;
  /** 마디별 코드 주파수 배열 (Hz) */
  chords: number[][];
  /** 하프/멜로디 아르페지오 음계 (Hz) */
  melody: number[];
  /** 베이스 루트 (Hz) */
  bass: number[];
  /** 북소리(팀파니) 강도 0~1 */
  drumGain: number;
  /** 패드 필터 컷오프 주파수 (Hz) */
  cutoff: number;
  /** 멜로디 음색 */
  leadType: OscillatorType;
}

// 음표 주파수 헬퍼 (Hz)
const N = {
  D2: 73.42,
  Eb2: 77.78,
  F2: 87.31,
  G2: 98.0,
  A2: 110.0,
  Bb2: 116.54,
  C3: 130.81,
  D3: 146.83,
  Eb3: 155.56,
  E3: 164.81,
  F3: 174.61,
  Fs3: 185.0,
  G3: 196.0,
  A3: 220.0,
  Bb3: 233.08,
  B3: 246.94,
  C4: 261.63,
  Cs4: 277.18,
  D4: 293.66,
  Eb4: 311.13,
  E4: 329.63,
  F4: 349.23,
  Fs4: 369.99,
  G4: 392.0,
  A4: 440.0,
  Bb4: 466.16,
  B4: 493.88,
  C5: 523.25,
  D5: 587.33,
  E5: 659.25,
  F5: 698.46,
  Fs5: 739.99,
  A5: 880.0,
};

const SCENES: Record<BgmScene, SceneConfig> = {
  // 여관 · 모험 준비 (따뜻하고 신비로운 D 도리안)
  lobby: {
    bpm: 66,
    bass: [N.D2, N.C3, N.G2, N.A2],
    chords: [
      [N.D3, N.F3, N.A3, N.E4],
      [N.C3, N.E3, N.G3, N.B3],
      [N.G3, N.Bb3, N.D4, N.F4],
      [N.A3, N.D4, N.E4, N.A4],
    ],
    melody: [N.A4, N.F4, N.E4, N.D4, N.G4, N.E4, N.D4, N.C4, N.F4, N.D4, N.A3, N.D4, N.E4, N.A4, N.G4, N.E4],
    drumGain: 0.0,
    cutoff: 900,
    leadType: "triangle",
  },
  // 전장 · 영웅들의 차례 (긴장감 있는 모험 D 마이너)
  hero_turn: {
    bpm: 92,
    bass: [N.D2, N.Bb2, N.C3, N.A2],
    chords: [
      [N.D3, N.F3, N.A3],
      [N.Bb2, N.D3, N.F3],
      [N.C3, N.E3, N.G3],
      [N.A2, N.C3, N.E3],
    ],
    melody: [N.D4, N.A4, N.F4, N.A4, N.Bb4, N.A4, N.G4, N.F4, N.E4, N.G4, N.C5, N.G4, N.A4, N.E4, N.F4, N.E4],
    drumGain: 0.24,
    cutoff: 1150,
    leadType: "triangle",
  },
  // 어둠의 군주 차례 (불길하고 무거운 D 프리지안)
  overlord_turn: {
    bpm: 76,
    bass: [N.D2, N.Eb2, N.C3, N.D2],
    chords: [
      [N.D3, N.F3, N.A3],
      [N.Eb3, N.G3, N.Bb3],
      [N.C3, N.Eb3, N.G3],
      [N.D3, N.Eb3, N.A3],
    ],
    melody: [N.D4, N.Eb4, N.D4, N.A3, N.Bb3, N.Eb4, N.D4, N.C4, N.G3, N.C4, N.Eb4, N.D4, N.Eb4, N.D4, N.A3, N.D4],
    drumGain: 0.36,
    cutoff: 680,
    leadType: "sawtooth",
  },
  // 원정대 승리 (밝고 웅장한 D 메이저 팡파르)
  victory: {
    bpm: 88,
    bass: [N.D2, N.G2, N.A2, N.D2],
    chords: [
      [N.D3, N.Fs3, N.A3, N.D4],
      [N.G3, N.B3, N.D4, N.G4],
      [N.A3, N.Cs4, N.E4, N.A4],
      [N.D3, N.Fs3, N.A3, N.D4],
    ],
    melody: [N.D4, N.Fs4, N.A4, N.D5, N.B4, N.G4, N.D5, N.B4, N.A4, N.E5, N.Fs5, N.E5, N.D5, N.A4, N.Fs4, N.D5],
    drumGain: 0.16,
    cutoff: 1500,
    leadType: "triangle",
  },
  // 어둠의 군주 승리 (무겁고 어두운 단조 종지)
  defeat: {
    bpm: 58,
    bass: [N.D2, N.G2, N.Bb2, N.A2],
    chords: [
      [N.D3, N.F3, N.A3],
      [N.G2, N.Bb2, N.D3],
      [N.Bb2, N.D3, N.F3],
      [N.A2, N.Cs4, N.E3],
    ],
    melody: [N.A4, N.F4, N.D4, N.A3, N.G4, N.D4, N.Bb3, N.G3, N.F4, N.D4, N.Bb3, N.D4, N.E4, N.Cs4, N.A3, N.D4],
    drumGain: 0.14,
    cutoff: 620,
    leadType: "sine",
  },
};

const STORAGE_KEY = "boardgame-bgm-enabled";
const BASE_VOLUME = 0.22;
const DUCKED_VOLUME = 0.065;

class RpgBgmEngine {
  private ctx: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private filter: BiquadFilterNode | null = null;
  private enabled = true;
  private ducked = false;
  private scene: BgmScene = "lobby";
  private step = 0;
  private timer: number | null = null;
  private unlockBound = false;
  private listeners = new Set<(enabled: boolean) => void>();

  constructor() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved === "0") this.enabled = false;
    } catch {
      // localStorage 미지원 환경 무시
    }
    this.bindAutoUnlock();
  }

  private bindAutoUnlock() {
    if (this.unlockBound || typeof window === "undefined") return;
    this.unlockBound = true;
    const unlock = () => {
      if (this.enabled) {
        this.ensureContext();
        if (this.ctx && this.ctx.state === "suspended") {
          void this.ctx.resume().then(() => this.startLoop());
        } else {
          this.startLoop();
        }
      }
    };
    window.addEventListener("pointerdown", unlock, { passive: true });
    window.addEventListener("keydown", unlock, { passive: true });
  }

  private ensureContext(): AudioContext | null {
    if (typeof window === "undefined") return null;
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return null;

    if (!this.ctx) {
      this.ctx = new AudioCtx();
      this.filter = this.ctx.createBiquadFilter();
      this.filter.type = "lowpass";
      this.filter.frequency.value = SCENES[this.scene].cutoff;
      this.filter.Q.value = 0.7;

      this.masterGain = this.ctx.createGain();
      this.masterGain.gain.value = 0.0001;

      this.filter.connect(this.masterGain);
      this.masterGain.connect(this.ctx.destination);
    }
    return this.ctx;
  }

  private targetVolume(): number {
    if (!this.enabled) return 0.0001;
    return this.ducked ? DUCKED_VOLUME : BASE_VOLUME;
  }

  private rampMasterGain(duration = 0.55) {
    if (!this.ctx || !this.masterGain) return;
    const now = this.ctx.currentTime;
    this.masterGain.gain.cancelScheduledValues(now);
    this.masterGain.gain.setValueAtTime(Math.max(0.0001, this.masterGain.gain.value), now);
    this.masterGain.gain.linearRampToValueAtTime(this.targetVolume(), now + duration);
  }

  public isEnabled(): boolean {
    return this.enabled;
  }

  public subscribe(fn: (enabled: boolean) => void): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  public setEnabled(next: boolean): void {
    this.enabled = next;
    try {
      localStorage.setItem(STORAGE_KEY, next ? "1" : "0");
    } catch {
      // ignore
    }
    this.listeners.forEach((fn) => fn(next));

    if (next) {
      const ctx = this.ensureContext();
      if (ctx) {
        if (ctx.state === "suspended") {
          void ctx.resume().then(() => {
            this.rampMasterGain(0.7);
            this.startLoop();
          });
        } else {
          this.rampMasterGain(0.7);
          this.startLoop();
        }
      }
    } else {
      this.rampMasterGain(0.35);
      this.stopLoop();
    }
  }

  public toggle(): boolean {
    this.setEnabled(!this.enabled);
    return this.enabled;
  }

  public setScene(next: BgmScene): void {
    if (this.scene === next) return;
    this.scene = next;
    this.step = 0;

    if (this.ctx && this.filter) {
      const now = this.ctx.currentTime;
      this.filter.frequency.cancelScheduledValues(now);
      this.filter.frequency.setValueAtTime(this.filter.frequency.value, now);
      this.filter.frequency.linearRampToValueAtTime(SCENES[next].cutoff, now + 0.9);
    }

    if (this.enabled && this.timer !== null) {
      this.stopLoop();
      this.startLoop();
    }
  }

  public setDucking(ducked: boolean): void {
    if (this.ducked === ducked) return;
    this.ducked = ducked;
    this.rampMasterGain(0.28);
  }

  private startLoop() {
    if (!this.enabled || !this.ctx || this.ctx.state !== "running") return;
    if (this.timer !== null) return;

    this.rampMasterGain(0.6);
    const tick = () => {
      if (!this.enabled || !this.ctx || this.ctx.state !== "running") {
        this.stopLoop();
        return;
      }
      this.playStep();
      const cfg = SCENES[this.scene];
      const stepMs = Math.round((60 / cfg.bpm / 2) * 1000); // 8분음표 간격
      this.timer = window.setTimeout(tick, stepMs);
    };
    tick();
  }

  private stopLoop() {
    if (this.timer !== null) {
      window.clearTimeout(this.timer);
      this.timer = null;
    }
  }

  private playStep() {
    if (!this.ctx || !this.filter) return;
    const cfg = SCENES[this.scene];
    const now = this.ctx.currentTime;
    const stepDur = 60 / cfg.bpm / 2;
    const barIdx = Math.floor(this.step / 4) % cfg.chords.length;
    const beatInBar = this.step % 4;

    // 1) 매 마디 첫 박: 따뜻한 현악/드론 패드 + 저음 베이스
    if (beatInBar === 0) {
      const barDur = stepDur * 4.2;
      const chord = cfg.chords[barIdx];
      chord.forEach((freq) => {
        this.playVoice(freq, "sine", 0.085, now, 0.35, barDur);
      });
      const bassFreq = cfg.bass[barIdx % cfg.bass.length];
      this.playVoice(bassFreq, "triangle", 0.16, now, 0.15, barDur);
    }

    // 2) 아르페지오 / 멜로디 (짝수 스텝 + 가끔 잔향)
    const melIdx = this.step % cfg.melody.length;
    const shouldPlayLead = this.scene === "lobby" ? beatInBar !== 3 : true;
    if (shouldPlayLead) {
      const freq = cfg.melody[melIdx];
      const gain = cfg.leadType === "sawtooth" ? 0.045 : 0.085;
      this.playVoice(freq, cfg.leadType, gain, now, 0.02, stepDur * 1.45);
    }

    // 3) 팀파니 / 전쟁 북소리 펄스 (전투 & 어둠의 군주 턴)
    if (cfg.drumGain > 0 && (beatInBar === 0 || (this.scene === "hero_turn" && beatInBar === 2))) {
      this.playTimpani(now, beatInBar === 0 ? cfg.drumGain : cfg.drumGain * 0.55);
    }

    this.step = (this.step + 1) % 64;
  }

  private playVoice(
    freq: number,
    type: OscillatorType,
    peakGain: number,
    startTime: number,
    attack: number,
    duration: number
  ) {
    if (!this.ctx || !this.filter) return;
    const osc = this.ctx.createOscillator();
    const g = this.ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, startTime);

    g.gain.setValueAtTime(0.0001, startTime);
    g.gain.linearRampToValueAtTime(peakGain, startTime + attack);
    g.gain.exponentialRampToValueAtTime(0.0001, startTime + duration);

    osc.connect(g);
    g.connect(this.filter);
    osc.start(startTime);
    osc.stop(startTime + duration + 0.05);
  }

  private playTimpani(startTime: number, peakGain: number) {
    if (!this.ctx || !this.filter) return;
    const osc = this.ctx.createOscillator();
    const g = this.ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(92, startTime);
    osc.frequency.exponentialRampToValueAtTime(42, startTime + 0.24);

    g.gain.setValueAtTime(0.0001, startTime);
    g.gain.linearRampToValueAtTime(peakGain, startTime + 0.012);
    g.gain.exponentialRampToValueAtTime(0.0001, startTime + 0.34);

    osc.connect(g);
    g.connect(this.filter);
    osc.start(startTime);
    osc.stop(startTime + 0.38);
  }
}

export const bgm = new RpgBgmEngine();

export function setBgmScene(scene: BgmScene): void {
  bgm.setScene(scene);
}

export function setBgmDucking(ducked: boolean): void {
  bgm.setDucking(ducked);
}

export function toggleBgm(): boolean {
  return bgm.toggle();
}

export function isBgmEnabled(): boolean {
  return bgm.isEnabled();
}

export function subscribeBgm(fn: (enabled: boolean) => void): () => void {
  return bgm.subscribe(fn);
}
