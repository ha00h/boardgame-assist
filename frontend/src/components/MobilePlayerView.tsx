import React, { useState } from "react";
import { BookOpen, Map as MapIcon, Swords, Wifi, WifiOff } from "lucide-react";
import { heroNameKo, type ReachableTarget } from "../lib/gameHelpers";
import type { GameState, StaticCatalog } from "../lib/types";
import { BoardGrid } from "./BoardGrid";
import { HeroActionPanel } from "./HeroActionPanel";
import { HeroPortrait } from "./HeroPortrait";
import { RuleMasterPanel } from "./RuleMasterPanel";

export interface MobilePlayerViewProps {
  catalog: StaticCatalog;
  state: GameState;
  sessionId: number;
  heroId: string;
  onSelectHero?: (heroId: string) => void;
  connected: boolean;
  oneClickMove: boolean;
  onToggleOneClickMove: () => void;
  reachableCells: Map<string, ReachableTarget>;
  movePath: [number, number][];
  onClearPath: () => void;
  selectedTargetId: string | null;
  onSelectTarget: (id: string | null) => void;
  onCellClick: (x: number, y: number) => void;
  onAction: (action: Record<string, unknown>) => Promise<void>;
  busy: boolean;
  error?: string | null;
  /** 미리보기 프레임 내부용 스크롤 높이 제한 */
  framed?: boolean;
}

type MobileTab = "action" | "map" | "rag";

export const MobilePlayerView: React.FC<MobilePlayerViewProps> = ({
  catalog,
  state,
  sessionId,
  heroId,
  onSelectHero,
  connected,
  oneClickMove,
  onToggleOneClickMove,
  reachableCells,
  movePath,
  onClearPath,
  selectedTargetId,
  onSelectTarget,
  onCellClick,
  onAction,
  busy,
  error,
  framed = false,
}) => {
  const [tab, setTab] = useState<MobileTab>("action");
  const myHero = state.heroes[heroId];
  const isMyTurn = state.phase === "hero_turn" && state.active === heroId;

  const phaseLabel =
    state.phase === "hero_turn"
      ? isMyTurn
        ? "내 영웅 차례!"
        : state.active
          ? "동료 영웅 차례"
          : "영웅 차례 대기"
      : state.phase === "overlord_turn"
        ? "어둠의 군주 차례"
        : state.winner === "heroes"
          ? "원정대 승리!"
          : "군주 승리";

  const phaseBadgeClass = isMyTurn
    ? "bg-emerald-950/90 text-emerald-200 border-emerald-500/70"
    : state.phase === "overlord_turn"
      ? "bg-purple-950/90 text-purple-200 border-purple-500/60"
      : "bg-stone-900/90 text-amber-200 border-amber-700/50";

  return (
    <div
      className={`${
        framed ? "h-full" : "min-h-screen pb-10"
      } rpg-bg text-amber-50 flex flex-col`}
    >
      {/* 모바일 상단 RPG 헤더 */}
      <header className="sticky top-0 z-20 rpg-parchment-banner px-3.5 py-2.5 flex items-center justify-between gap-2.5">
        <div className="flex items-center gap-2.5 min-w-0">
          {myHero && (
            <HeroPortrait
              heroId={myHero.id}
              className={`w-10 h-10 shrink-0 ${
                isMyTurn ? "ring-2 ring-emerald-400" : ""
              }`}
            />
          )}
          <div className="min-w-0">
            <div className="text-[11px] text-amber-300/75 flex items-center gap-1.5">
              <span>모험 #{sessionId}</span>
              <span>·</span>
              <span>제 {state.round} 라운드</span>
            </div>
            <div className="font-bold text-sm font-fantasy text-amber-50 truncate">
              {myHero ? heroNameKo(catalog, myHero) : "영웅 선택"}
            </div>
          </div>
        </div>

        <div className="flex flex-col items-end gap-1 shrink-0">
          <span
            className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${phaseBadgeClass}`}
          >
            {phaseLabel}
          </span>
          <span
            className={`text-[10px] flex items-center gap-1 ${
              connected ? "text-emerald-400" : "text-stone-400"
            }`}
          >
            {connected ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
            {connected ? "동기화" : "재연결"}
          </span>
        </div>
      </header>

      {/* 본문 영역 */}
      <div
        className={`w-full max-w-lg mx-auto p-3 space-y-3 ${
          framed ? "max-h-[700px] overflow-y-auto" : ""
        }`}
      >
        {/* 3단 모바일 컨트롤 탭 */}
        <div className="grid grid-cols-3 gap-1 bg-stone-950/90 border border-amber-900/45 p-1 rounded-xl text-xs font-bold">
          <button
            type="button"
            onClick={() => setTab("action")}
            className={`py-2 rounded-lg flex items-center justify-center gap-1 transition ${
              tab === "action"
                ? "bg-gradient-to-b from-amber-700 to-amber-900 text-amber-50 border border-amber-400/50 shadow"
                : "text-stone-400 hover:text-amber-100"
            }`}
          >
            <Swords className="w-3.5 h-3.5" /> 행동·공격
          </button>
          <button
            type="button"
            onClick={() => setTab("map")}
            className={`py-2 rounded-lg flex items-center justify-center gap-1 transition ${
              tab === "map"
                ? "bg-gradient-to-b from-emerald-800 to-emerald-950 text-amber-50 border border-emerald-500/50 shadow"
                : "text-stone-400 hover:text-amber-100"
            }`}
          >
            <MapIcon className="w-3.5 h-3.5" /> 전장 지도
          </button>
          <button
            type="button"
            onClick={() => setTab("rag")}
            className={`py-2 rounded-lg flex items-center justify-center gap-1 transition ${
              tab === "rag"
                ? "bg-gradient-to-b from-stone-700 to-stone-900 text-amber-100 border border-amber-600/50 shadow"
                : "text-stone-400 hover:text-amber-100"
            }`}
          >
            <BookOpen className="w-3.5 h-3.5" /> 룰 고서
          </button>
        </div>

        {error && (
          <div className="rounded-xl bg-rose-950/85 border border-rose-700 p-2.5 text-xs text-rose-200">
            {error}
          </div>
        )}

        {tab === "action" && (
          <div className="rpg-panel rounded-2xl p-3">
            <HeroActionPanel
              catalog={catalog}
              state={state}
              selectedHeroId={heroId}
              onSelectHero={onSelectHero}
              oneClickMove={oneClickMove}
              onToggleOneClickMove={onToggleOneClickMove}
              reachableCount={reachableCells.size}
              movePath={movePath}
              onClearPath={onClearPath}
              selectedTargetId={selectedTargetId}
              onSelectTarget={onSelectTarget}
              onAction={onAction}
              busy={busy}
            />
          </div>
        )}

        {tab === "map" && (
          <div className="rpg-panel rounded-2xl p-2.5 space-y-2">
            <div className="text-[11px] text-amber-200/80 px-1 flex items-center justify-between">
              <span>초록 칸을 탭해 이동 · 적을 탭해 공격 대상 지정</span>
              <span className="font-mono text-emerald-300 font-bold">
                이동 가능 {reachableCells.size}칸
              </span>
            </div>
            <BoardGrid
              catalog={catalog}
              width={catalog.map.width}
              height={catalog.map.height}
              cells={catalog.map.cells}
              state={state}
              reachableCells={reachableCells}
              movePath={movePath}
              selectedTargetId={selectedTargetId}
              compact
              onCellClick={onCellClick}
              onMonsterClick={(m) => {
                onSelectTarget(m.id);
                setTab("action");
              }}
            />
          </div>
        )}

        {tab === "rag" && (
          <div className="rpg-panel rounded-2xl p-3">
            <RuleMasterPanel />
          </div>
        )}
      </div>
    </div>
  );
};
