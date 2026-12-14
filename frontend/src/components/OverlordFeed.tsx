import React, { useState } from "react";
import { Bot, Skull, Volume2, VolumeX, Zap } from "lucide-react";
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
      <div className="rounded-xl bg-slate-800/80 border border-slate-700 p-3 space-y-2">
        <div className="flex items-center justify-between text-xs">
          <span className="font-bold text-amber-300 flex items-center gap-1.5">
            <Skull className="w-4 h-4" /> 오버로드 피로 토큰 (탈출)
          </span>
          <span className="font-extrabold text-amber-400">
            {state.overlord_fatigue_tokens} / 5
          </span>
        </div>
        <div className="flex gap-1.5">
          {[0, 1, 2, 3, 4].map((i) => (
            <div
              key={i}
              className={`h-2.5 flex-1 rounded-full ${
                i < state.overlord_fatigue_tokens ? "bg-amber-500" : "bg-slate-700"
              }`}
            />
          ))}
        </div>
      </div>

      {/* 실행 제어 */}
      <div className="rounded-xl bg-slate-800/80 border border-slate-700 p-3 space-y-2.5">
        <div className="flex items-center justify-between">
          <div className="flex gap-1.5 text-xs">
            <button
              type="button"
              onClick={() => setMode("ollama")}
              className={`px-2.5 py-1 rounded-lg font-semibold ${
                mode === "ollama"
                  ? "bg-purple-600 text-white"
                  : "bg-slate-900 text-slate-400 hover:text-white"
              }`}
            >
              Qwen3.5-4B (AI)
            </button>
            <button
              type="button"
              onClick={() => setMode("heuristic")}
              className={`px-2.5 py-1 rounded-lg font-semibold ${
                mode === "heuristic"
                  ? "bg-slate-600 text-white"
                  : "bg-slate-900 text-slate-400 hover:text-white"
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
            className="p-1.5 rounded-lg bg-slate-900 border border-slate-700 text-slate-300 hover:text-white"
            title={ttsEnabled ? "음성(TTS) 끄기" : "음성(TTS) 켜기"}
          >
            {ttsEnabled ? (
              <Volume2 className="w-4 h-4 text-emerald-400" />
            ) : (
              <VolumeX className="w-4 h-4" />
            )}
          </button>
        </div>

        <button
          type="button"
          disabled={busy || !isOverlordTurn}
          onClick={() => onRunOverlord(mode)}
          className="w-full py-2.5 rounded-xl bg-purple-600 hover:bg-purple-500 disabled:opacity-40 font-bold text-sm flex items-center justify-center gap-2 shadow"
        >
          {mode === "ollama" ? <Bot className="w-4 h-4" /> : <Zap className="w-4 h-4" />}
          {busy
            ? "AI 오버로드가 전략을 세우는 중..."
            : isOverlordTurn
              ? "오버로드 턴 실행"
              : "모든 영웅 턴 종료 후 실행 가능"}
        </button>
      </div>

      {/* 오버로드 대사 자막 + TTS 다시 듣기 */}
      {latestDialogue && (
        <div className="rounded-xl bg-purple-950/60 border border-purple-700/70 p-3 space-y-2">
          <div className="flex items-center justify-between text-[11px] text-purple-300 font-semibold">
            <span>오버로드 내레이션</span>
            <button
              type="button"
              onClick={() => speakKorean(latestDialogue)}
              className="flex items-center gap-1 hover:text-white"
            >
              <Volume2 className="w-3.5 h-3.5" /> 다시 듣기
            </button>
          </div>
          <p className="text-sm text-purple-100 leading-relaxed">“{latestDialogue}”</p>
        </div>
      )}

      {/* 몬스터별 의사결정 로그 (한글 이름 + 행동 배지) */}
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
                className="rounded-lg bg-slate-900/90 border border-slate-800 p-2.5 text-xs space-y-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-rose-300">{monLabel}</span>
                  <div className="flex items-center gap-1.5">
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-indigo-950 border border-indigo-700/70 text-indigo-200 font-semibold">
                      {parseKind(d.candidate_id)}
                    </span>
                    <span className="text-[10px] text-slate-500">
                      {d.source} · {(d.latency_ms / 1000).toFixed(1)}s
                    </span>
                  </div>
                </div>
                <div className="text-slate-300">{d.reason}</div>
                {d.dialogue && <div className="text-purple-200 italic">“{d.dialogue}”</div>}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
