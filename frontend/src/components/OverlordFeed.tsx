import React, { useState } from "react";
import { Bot, Crown, Skull, Volume2, VolumeX, Zap } from "lucide-react";
import { monsterNameKo } from "../lib/gameHelpers";
import { speakKorean, stopSpeaking } from "../lib/tts";
import type { GameState, OverlordDecision } from "../lib/types";

interface OverlordFeedProps {
  state: GameState;
  decisions: OverlordDecision[];
  ttsEnabled: boolean;
  onToggleTts: () => void;
  onRunOverlord: (mode: "ollama" | "heuristic") => Promise<void>;
  busy: boolean;
}

const KIND_KO: Record<string, string> = {
  escape: "출구 탈출",
  attack: "공격",
  move_attack: "이동 후 공격",
  move_exit: "출구로 전진",
  move_hero: "영웅에게 접근",
  discard_stun: "기절 해제",
  wait: "대기",
};

function parseKind(candidateId: string): string {
  const parts = candidateId.split(":");
  return KIND_KO[parts[1]] || parts[1] || "행동";
}

export const OverlordFeed: React.FC<OverlordFeedProps> = ({
  state,
  decisions,
  ttsEnabled,
  onToggleTts,
  onRunOverlord,
  busy,
}) => {
  const [mode, setMode] = useState<"ollama" | "heuristic">("ollama");
  const isOverlordTurn = state.phase === "overlord_turn";

  const latestDialogue = [...decisions].reverse().find((d) => d.dialogue)?.dialogue;

  return (
    <div className="space-y-3">
      {/* 오버로드 승리 게이지 */}
      <div className="rounded-xl rpg-card p-3 space-y-2">
        <div className="flex items-center justify-between text-xs">
          <span className="font-bold text-amber-200 font-fantasy flex items-center gap-1.5">
            <Skull className="w-4 h-4 text-rose-400" /> 어둠의 군주 탈출 게이지
          </span>
          <span className="font-extrabold text-amber-300 font-mono">
            {state.overlord_fatigue_tokens} / 5
          </span>
        </div>
        <div className="flex gap-1.5">
          {[0, 1, 2, 3, 4].map((i) => (
            <div
              key={i}
              className={`h-2.5 flex-1 rounded-full border ${
                i < state.overlord_fatigue_tokens
                  ? "bg-gradient-to-r from-rose-600 to-amber-500 border-amber-300/60"
                  : "bg-stone-950/90 border-stone-800"
              }`}
            />
          ))}
        </div>
      </div>

      {/* 실행 제어 */}
      <div className="rounded-xl rpg-card p-3 space-y-2.5">
        <div className="flex items-center justify-between">
          <div className="flex gap-1.5 text-xs">
            <button
              type="button"
              onClick={() => setMode("ollama")}
              className={`px-2.5 py-1 rounded-lg font-semibold border transition ${
                mode === "ollama"
                  ? "bg-purple-900/90 border-purple-400/60 text-amber-50"
                  : "bg-stone-950/80 border-stone-800 text-stone-400 hover:text-amber-100"
              }`}
            >
              Qwen3.5-4B (AI)
            </button>
            <button
              type="button"
              onClick={() => setMode("heuristic")}
              className={`px-2.5 py-1 rounded-lg font-semibold border transition ${
                mode === "heuristic"
                  ? "bg-stone-800 border-amber-600/60 text-amber-100"
                  : "bg-stone-950/80 border-stone-800 text-stone-400 hover:text-amber-100"
              }`}
            >
              휴리스틱 (즉시)
            </button>
          </div>
          <button
            type="button"
            onClick={() => {
              if (ttsEnabled) stopSpeaking();
              onToggleTts();
            }}
            className="p-1.5 rounded-lg bg-stone-950/80 border border-amber-900/50 text-amber-200 hover:text-white"
            title={ttsEnabled ? "음성(TTS) 끄기" : "음성(TTS) 켜기"}
          >
            {ttsEnabled ? (
              <Volume2 className="w-4 h-4 text-emerald-400" />
            ) : (
              <VolumeX className="w-4 h-4 text-stone-500" />
            )}
          </button>
        </div>

        <button
          type="button"
          disabled={busy || !isOverlordTurn}
          onClick={() => onRunOverlord(mode)}
          className="w-full py-2.5 rounded-xl bg-gradient-to-b from-purple-800 to-purple-950 hover:from-purple-700 hover:to-purple-900 border border-amber-400/50 disabled:opacity-40 font-bold text-sm text-amber-50 flex items-center justify-center gap-2 shadow font-fantasy tracking-wide"
        >
          {mode === "ollama" ? <Bot className="w-4 h-4 text-amber-300" /> : <Zap className="w-4 h-4 text-amber-300" />}
          {busy
            ? "어둠의 군주가 계략을 짜는 중..."
            : isOverlordTurn
              ? "어둠의 군주 턴 실행"
              : "모든 영웅 턴 종료 후 실행 가능"}
        </button>
      </div>

      {/* 오버로드 대사 자막 + TTS 다시 듣기 */}
      {latestDialogue && (
        <div className="rounded-xl bg-gradient-to-b from-[#2a152e]/90 to-[#180d1b]/95 border border-amber-500/40 p-3 space-y-2">
          <div className="flex items-center justify-between text-[11px] text-amber-300/90 font-semibold">
            <span className="flex items-center gap-1 font-fantasy">
              <Crown className="w-3.5 h-3.5" /> 어둠의 군주 내레이션
            </span>
            <button
              type="button"
              onClick={() => speakKorean(latestDialogue)}
              className="flex items-center gap-1 hover:text-amber-100"
            >
              <Volume2 className="w-3.5 h-3.5" /> 다시 듣기
            </button>
          </div>
          <p className="text-sm text-amber-100 font-fantasy leading-relaxed">“{latestDialogue}”</p>
        </div>
      )}

      {/* 몬스터별 의사결정 로그 */}
      {decisions.length > 0 && (
        <div className="space-y-1.5 max-h-60 overflow-y-auto pr-1">
          {decisions.map((d, i) => {
            const mon = state.monsters[d.monster_id];
            const monLabel = mon
              ? monsterNameKo(mon)
              : d.monster_id.startsWith("ettin")
                ? "에틴 마울러"
                : "고블린 궁수";
            return (
              <div
                key={`${d.monster_id}-${i}`}
                className="rounded-lg rpg-card p-2.5 text-xs space-y-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-rose-300 font-fantasy">{monLabel}</span>
                  <div className="flex items-center gap-1.5">
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-950/90 border border-amber-700/60 text-amber-200 font-semibold">
                      {parseKind(d.candidate_id)}
                    </span>
                    <span className="text-[10px] text-stone-500">
                      {d.source} · {(d.latency_ms / 1000).toFixed(1)}s
                    </span>
                  </div>
                </div>
                <div className="text-stone-300">{d.reason}</div>
                {d.dialogue && (
                  <div className="text-amber-200/90 italic font-fantasy">“{d.dialogue}”</div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
