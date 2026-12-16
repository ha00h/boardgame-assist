/**
 * 한국어 어둠의 군주 음성(TTS) 재생:
 * 1) 백엔드 edge-tts (`POST /api/tts`, ko-KR-InJoonNeural 중저음) 우선 재생 + 클라이언트 메모리 캐시
 * 2) 오프라인 미리보기 모드에서는 사전 생성된 edge-tts 샘플 MP3 재생
 * 3) 네트워크/백엔드 미연결 시 브라우저 Web Speech API로 자연스럽게 폴백
 */

import { setBgmDucking } from "./bgm";

const OFFLINE_SAMPLES: Record<string, string> = {
  "어리석은 침입자들아, 이 숲에서 살아 나갈 생각은 버려라!":
    "/assets/audio/overlord_sample.mp3",
  "화살 비를 퍼부어라! 한 놈도 보내지 마라!":
    "/assets/audio/overlord_sample_2.mp3",
  "마울러가 쓰러지고 숲의 안개가 걷혔다. 아린의 성문이 영웅들을 맞이한다.":
    "/assets/audio/epilogue_victory.mp3",
  "고블린들이 어둠 속으로 사라졌다. 아린을 향한 그림자가 한층 짙어진다.":
    "/assets/audio/epilogue_defeat.mp3",
};

const blobUrlCache = new Map<string, string>();
let currentAudio: HTMLAudioElement | null = null;
let playRequestId = 0;

export function isTtsSupported(): boolean {
  return typeof window !== "undefined" && ("Audio" in window || "speechSynthesis" in window);
}

export function stopSpeaking(): void {
  playRequestId += 1;
  if (currentAudio) {
    currentAudio.pause();
    currentAudio.currentTime = 0;
    currentAudio = null;
  }
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  setBgmDucking(false);
}

function playAudioUrl(url: string, reqId: number): Promise<boolean> {
  return new Promise((resolve) => {
    if (reqId !== playRequestId) {
      resolve(false);
      return;
    }
    const audio = new Audio(url);
    audio.volume = 1.0;
    currentAudio = audio;
    audio.onended = () => {
      if (currentAudio === audio) currentAudio = null;
      setBgmDucking(false);
    };
    audio.onerror = () => {
      if (currentAudio === audio) currentAudio = null;
      setBgmDucking(false);
      resolve(false);
    };
    setBgmDucking(true);
    audio
      .play()
      .then(() => resolve(true))
      .catch(() => {
        if (currentAudio === audio) currentAudio = null;
        setBgmDucking(false);
        resolve(false);
      });
  });
}

function speakWebSpeechFallback(text: string): boolean {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return false;
  try {
    const synth = window.speechSynthesis;
    const doSpeak = () => {
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = "ko-KR";
      utter.volume = 1.0;
      utter.rate = 0.95;
      utter.pitch = 0.82;
      const voices = synth.getVoices();
      const koVoice =
        voices.find((v) => v.lang.toLowerCase() === "ko-kr") ||
        voices.find((v) => v.lang.toLowerCase().startsWith("ko"));
      if (koVoice) utter.voice = koVoice;
      utter.onstart = () => setBgmDucking(true);
      utter.onend = () => setBgmDucking(false);
      utter.onerror = () => setBgmDucking(false);
      if (synth.paused) synth.resume();
      synth.speak(utter);
    };
    if (synth.speaking || synth.pending) {
      synth.cancel();
      window.setTimeout(doSpeak, 60);
    } else {
      doSpeak();
    }
    return true;
  } catch {
    return false;
  }
}

async function speakEdgeTts(text: string, reqId: number): Promise<boolean> {
  // 1) 이미 캐시된 Blob URL 즉시 재생
  const cachedUrl = blobUrlCache.get(text);
  if (cachedUrl) {
    return playAudioUrl(cachedUrl, reqId);
  }

  // 2) 오프라인 미리보기 샘플이 있는 문장이면 즉시 로컬 MP3 재생 (백엔드 불필요)
  const offlineSample = OFFLINE_SAMPLES[text];
  if (offlineSample) {
    const ok = await playAudioUrl(offlineSample, reqId);
    if (ok) return true;
  }

  // 3) 라이브 백엔드 /api/tts 호출
  try {
    const res = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    if (!res.ok) return false;
    const blob = await res.blob();
    if (blob.size === 0 || reqId !== playRequestId) return false;
    const url = URL.createObjectURL(blob);
    blobUrlCache.set(text, url);
    return playAudioUrl(url, reqId);
  } catch {
    return false;
  }
}

export function speakKorean(text: string): boolean {
  const cleaned = text.trim();
  if (!cleaned || !isTtsSupported()) return false;

  stopSpeaking();
  const reqId = playRequestId;

  void speakEdgeTts(cleaned, reqId).then((played) => {
    if (!played && reqId === playRequestId) {
      speakWebSpeechFallback(cleaned);
    }
  });
  return true;
}
