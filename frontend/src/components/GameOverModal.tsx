import React from "react";
import { RotateCcw, Skull, Trophy } from "lucide-react";
import { heroNameKo } from "../lib/gameHelpers";
import type { GameEvent, GameState, StaticCatalog } from "../lib/types";

interface GameOverModalProps {
  catalog: StaticCatalog;
  state: GameState;
  events: GameEvent[];
  onGoLobby: () => void;
  onDismiss: () => void;
}

export const GameOverModal: React.FC<GameOverModalProps> = ({
  catalog,
  state,
  events,
  onGoLobby,
  onDismiss,
}) => {
  const heroesWon = state.winner === "heroes";

  return (
    <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-amber-500/60 rounded-2xl max-w-lg w-full p-6 space-y-5 shadow-2xl">
        <div className="text-center space-y-2">
          <div
            className={`w-14 h-14 mx-auto rounded-full flex items-center justify-center ${
              heroesWon ? "bg-emerald-900/80 text-emerald-300" : "bg-purple-900/80 text-purple-300"
            }`}
          >
            {heroesWon ? <Trophy className="w-8 h-8" /> : <Skull className="w-8 h-8" />}
          </div>
          <h2 className="text-2xl font-extrabold text-white">
            {heroesWon ? "영웅 승리!" : "오버로드 승리!"}
          </h2>
          <p className="text-sm text-slate-300">
            {heroesWon
              ? "에틴 마울러를 물리치고 아힌으로 향하는 길을 지켜냈습니다."
              : "고블린 궁수들이 출구로 탈출해 오버로드가 피로 토큰 5개를 모두 모았습니다."}
          </p>
        </div>

        <div className="grid grid-cols-3 gap-2 text-center text-xs">
          <div className="rounded-xl bg-slate-800 p-2.5">
            <div className="text-slate-400">총 라운드</div>
            <div className="text-lg font-extrabold text-white">{state.round}R</div>
          </div>
          <div className="rounded-xl bg-slate-800 p-2.5">
            <div className="text-slate-400">오버로드 토큰</div>
            <div className="text-lg font-extrabold text-amber-400">
              {state.overlord_fatigue_tokens} / 5
            </div>
          </div>
          <div className="rounded-xl bg-slate-800 p-2.5">
            <div className="text-slate-400">남은 몬스터</div>
            <div className="text-lg font-extrabold text-rose-400">
              {Object.keys(state.monsters).length}마리
            </div>
          </div>
        </div>

        <div className="space-y-1.5">
          <div className="text-xs font-bold text-slate-400">영웅 최종 상태</div>
          <div className="grid gap-1.5">
            {Object.values(state.heroes).map((h) => (
              <div
                key={h.id}
                className="flex items-center justify-between px-3 py-2 rounded-lg bg-slate-800/70 text-xs"
              >
                <span className="font-semibold text-white">{heroNameKo(catalog, h)}</span>
                <span className="text-slate-300">
                  체력 {Math.max(0, h.max_health - h.damage)}/{h.max_health} · 피로 {h.fatigue}/{h.stamina}
                  {h.knocked_out ? " (쓰러짐)" : ""}
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="text-[11px] text-slate-400">
          마지막 기록: {events[events.length - 1]?.text || "게임 종료"}
        </div>

        <div className="flex gap-2">
          <button
            type="button"
            onClick={onDismiss}
            className="flex-1 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold"
          >
            보드 계속 보기
          </button>
          <button
            type="button"
            onClick={onGoLobby}
            className="flex-1 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-xs font-bold flex items-center justify-center gap-1.5"
          >
            <RotateCcw className="w-4 h-4" /> 새 게임 / 로비
          </button>
        </div>
      </div>
    </div>
  );
};
