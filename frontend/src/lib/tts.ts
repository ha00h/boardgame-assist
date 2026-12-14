/** Web Speech API 기반 한국어 TTS 재생 (미지원 환경에서는 조용히 자막만 표시). */

export function isTtsSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

export function stopSpeaking(): void {
  if (isTtsSupported()) {
    window.speechSynthesis.cancel();
  }
}

export function speakKorean(text: string): boolean {
  if (!text.trim() || !isTtsSupported()) return false;
  try {
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = "ko-KR";
    utter.rate = 0.95;
    utter.pitch = 0.82; // 약간 낮고 묵직한 오버로드 톤
    const voices = window.speechSynthesis.getVoices();
    const koVoice = voices.find((v) => v.lang.toLowerCase().startsWith("ko"));
    if (koVoice) utter.voice = koVoice;
    window.speechSynthesis.speak(utter);
    return true;
  } catch {
    return false;
  }
}
