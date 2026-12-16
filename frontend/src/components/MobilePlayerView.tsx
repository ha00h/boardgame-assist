import React, { useMemo, useRef, useState } from "react";
import {
  Crown,
  Heart,
  RotateCcw,
  Skull,
  Trophy,
  Users,
  Wifi,
  WifiOff,
  Zap,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { heroNameKo, heroShortKo, type ReachableTarget } from "../lib/gameHelpers";
import type { GameEvent, GameState, StaticCatalog } from "../lib/types";
import { BoardGrid } from "./BoardGrid";
import { ContextRuleChatDrawer } from "./ContextRuleChatDrawer";
import { DefenseRollModal, type DefensePendingInfo } from "./DefenseRollModal";
import { HeroPortrait } from "./HeroPortrait";
import { PlayerCharacterCard } from "./PlayerCharacterCard";
import { PlayerCommandBar } from "./PlayerCommandBar";
import { PlayerGameOverModal } from "./PlayerGameOverModal";

export interface MobilePlayerViewProps {
  catalog: StaticCatalog;
  state: GameState;
  sessionId: number;
  heroId: string;
  connected: boolean;
  oneClickMove?: boolean;
  onToggleOneClickMove?: () => void;
  reachableCells: Map<string, ReachableTarget>;
  movePath: [number, number][];
  onClearPath?: () => void;
  selectedTargetId: string | null;
  onSelectTarget: (id: string | null) => void;
  onCellClick: (x: number, y: number) => void;
  onAction: (action: Record<string, unknown>) => Promise<void>;
  busy: boolean;
  error?: string | null;
  events?: GameEvent[];
  onGoLobby?: () => void;
  /** 미리보기 프레임 내부용 레이아웃 */
  framed?: boolean;
  /** auto: 화면 크기에 따라 자동 전환 / mobile: 1단 모바일 고정 / tablet: 2단 태블릿 고정 */
  layoutMode?: "auto" | "mobile" | "tablet";
  isPreview?: boolean;
}

export const MobilePlayerView: React.FC<MobilePlayerViewProps> = ({
  catalog,
  state,
  sessionId,
  heroId,
  connected,
  reachableCells,
  movePath,
  selectedTargetId,
  onSelectTarget,
  onCellClick,
  onAction,
  busy,
  error,
  framed = false,
  layoutMode = "auto",
  isPreview = false,
}) => {
  const [mapZoom, setMapZoom] = useState(1);
  const [dismissedGameOver, setDismissedGameOver] = useState(false);
  const pinchRef = useRef<{ startDist: number; startZoom: number } | null>(null);
  const myHero = state.heroes[heroId];
  const isMyTurn = state.phase === "hero_turn" && state.active === heroId;
  const actionsLeft = isMyTurn ? state.actions_left : 0;

  const isTabletForced = layoutMode === "tablet";
  const isMobileForced = layoutMode === "mobile";

  const mauler = Object.values(state.monsters).find((m) => m.is_mauler);
  const maulerHp = mauler ? Math.max(0, mauler.max_health - mauler.damage) : 0;
  const maulerMax = mauler ? mauler.max_health : 0;

  const allies = useMemo(
    () => Object.values(state.heroes).filter((h) => h.id !== heroId),
    [state.heroes, heroId]
  );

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

  const zoomIn = () => setMapZoom((z) => Math.min(2.5, Number((z + 0.3).toFixed(2))));
  const zoomOut = () => setMapZoom((z) => Math.max(1, Number((z - 0.3).toFixed(2))));
  const resetZoom = () => setMapZoom(1);

  const handleTouchStart = (e: React.TouchEvent<HTMLDivElement>) => {
    if (e.touches.length === 2) {
      const [t1, t2] = [e.touches[0], e.touches[1]];
      const dist = Math.hypot(t2.clientX - t1.clientX, t2.clientY - t1.clientY);
      if (dist > 0) {
        pinchRef.current = { startDist: dist, startZoom: mapZoom };
      }
    }
  };

  const handleTouchMove = (e: React.TouchEvent<HTMLDivElement>) => {
    if (e.touches.length === 2 && pinchRef.current) {
      e.preventDefault();
      const [t1, t2] = [e.touches[0], e.touches[1]];
      const dist = Math.hypot(t2.clientX - t1.clientX, t2.clientY - t1.clientY);
      const nextZoom = Math.min(
        2.5,
        Math.max(1, pinchRef.current.startZoom * (dist / pinchRef.current.startDist))
      );
      setMapZoom(Number(nextZoom.toFixed(2)));
    }
  };

  const handleTouchEnd = (e: React.TouchEvent<HTMLDivElement>) => {
    if (e.touches.length < 2) {
      pinchRef.current = null;
    }
  };

  const containerHeightClass = framed
    ? isTabletForced
      ? "h-[740px]"
      : "h-[760px]"
    : "h-screen";

  const bodyGridClass = isTabletForced
    ? "grid grid-cols-[minmax(0,1fr)_360px] gap-3 p-3"
    : isMobileForced
      ? "flex flex-col"
      : "flex flex-col md:grid md:grid-cols-[minmax(0,1fr)_360px] md:gap-3 md:p-3 max-w-[1440px] w-full mx-auto";

  const mapSectionClass = isTabletForced
    ? "h-full rounded-2xl border"
    : isMobileForced
      ? "h-[255px] border-b"
      : "h-[36vh] min-h-[230px] max-h-[340px] border-b md:h-full md:max-h-none md:rounded-2xl md:border";

  const sheetSectionClass = isTabletForced
    ? "p-0 pb-6"
    : isMobileForced
      ? "p-2.5 pb-14"
      : "p-2.5 pb-14 md:p-0 md:pb-6";

  const showTabletExtrasClass = isTabletForced
    ? "block"
    : isMobileForced
      ? "hidden"
      : "hidden md:block";

  const doneSet = new Set(state.done_heroes || []);
  const defensePending = (
    state as unknown as { defense_pending?: DefensePendingInfo | null }
  ).defense_pending;

  return (
    <div
      className={`relative ${containerHeightClass} rpg-bg text-amber-50 flex flex-col overflow-hidden`}
    >
      {/* 상단 내 영웅 전용 헤더 */}
      <header className="shrink-0 z-20 rpg-parchment-banner px-3 py-2 flex items-center justify-between gap-2">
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
            <div className="text-[10px] text-amber-300/75 flex items-center gap-1.5">
              <span>모험 #{sessionId}</span>
              <span>·</span>
              <span>제 {state.round} 라운드</span>
            </div>
            <div className="font-bold text-sm font-fantasy text-amber-50 truncate leading-tight">
              {myHero ? heroNameKo(catalog, myHero) : "내 영웅"}
            </div>
            {myHero && (
              <div className="flex items-center gap-2 text-[10px] text-stone-300 mt-0.5">
                <span className="flex items-center gap-1">
                  남은 행동:
                  <span className="inline-flex gap-0.5">
                    {[0, 1].map((idx) => (
                      <span
                        key={idx}
                        className={`w-2 h-2 rounded-full inline-block ${
                          idx < actionsLeft
                            ? "bg-emerald-400 shadow-[0_0_6px_rgba(52,211,153,0.8)]"
                            : "bg-stone-700"
                        }`}
                      />
                    ))}
                  </span>
                </span>
                <span className="text-stone-600">|</span>
                <span className="flex items-center gap-0.5 text-amber-300 font-mono">
                  <Zap className="w-2.5 h-2.5" /> {myHero.fatigue}/{myHero.stamina}
                </span>
              </div>
            )}
          </div>

          {/* 태블릿용 퀘스트 목표 1줄 요약 바 */}
          <div
            className={`${showTabletExtrasClass} pl-3 ml-1 border-l border-amber-900/50`}
          >
            <div className="flex items-center gap-2 text-[11px]">
              <span className="px-2 py-0.5 rounded-md bg-stone-900/85 border border-purple-800/60 text-purple-200 flex items-center gap-1">
                <Crown className="w-3 h-3 text-amber-300" />
                마울러 {mauler ? `체력 ${maulerHp}/${maulerMax}` : "처치됨!"}
              </span>
              <span className="px-2 py-0.5 rounded-md bg-stone-900/85 border border-rose-800/60 text-rose-200 flex items-center gap-1">
                <Skull className="w-3 h-3 text-rose-400" />
                탈출 {state.overlord_fatigue_tokens} / 5
              </span>
            </div>
          </div>
        </div>

        <div className="flex flex-col items-end gap-0.5 shrink-0">
          {state.phase === "ended" && dismissedGameOver ? (
            <button
              type="button"
              onClick={() => setDismissedGameOver(false)}
              className="px-2 py-0.5 rounded-full text-[10px] font-bold border bg-amber-900/90 hover:bg-amber-800 text-amber-100 border-amber-400/70 flex items-center gap-1"
            >
              <Trophy className="w-3 h-3 text-amber-300" /> 결산 보기
            </button>
          ) : (
            <span
              key={phaseLabel}
              className={`animate-phase-flash px-2 py-0.5 rounded-full text-[10px] font-bold border ${phaseBadgeClass}`}
            >
              {phaseLabel}
            </span>
          )}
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

      {/* 몬스터 공격 시 방어 주사위 팝업 (랜덤으로 하기 / 수동 입력) */}
      {defensePending?.target === myHero?.id && myHero && (
        <DefenseRollModal
          catalog={catalog}
          state={state}
          hero={myHero}
          pending={defensePending}
          busy={busy}
          onSubmit={async (dice) => {
            await onAction({
              type: "defense_roll",
              hero: myHero.id,
              dice,
            });
          }}
        />
      )}

      {/* 본문 */}
      <div className={`flex-1 min-h-0 ${bodyGridClass}`}>
        {/* 1) 확대·축소 전장 지도 */}
        <section
          className={`relative min-w-0 shrink-0 bg-stone-950/95 border-amber-900/50 ${mapSectionClass} overflow-hidden flex flex-col`}
        >
          {/* 지도 확대/축소 컨트롤 */}
          <div className="absolute top-2 right-2 z-30 flex items-center gap-1 bg-stone-950/90 border border-amber-700/60 rounded-lg p-1 shadow-lg">
            <button
              type="button"
              onClick={zoomOut}
              disabled={mapZoom <= 1}
              className="p-1 rounded hover:bg-stone-800 text-amber-200 disabled:opacity-35"
              title="지도 축소"
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <span className="text-[10px] font-mono text-amber-200 px-1 min-w-[34px] text-center">
              {Math.round(mapZoom * 100)}%
            </span>
            <button
              type="button"
              onClick={zoomIn}
              disabled={mapZoom >= 2.5}
              className="p-1 rounded hover:bg-stone-800 text-amber-200 disabled:opacity-35"
              title="지도 확대"
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
            {mapZoom > 1 && (
              <button
                type="button"
                onClick={resetZoom}
                className="p-1 rounded hover:bg-stone-800 text-stone-300 hover:text-amber-100 border-l border-stone-800 pl-1.5"
                title="100% 초기화"
              >
                <RotateCcw className="w-3 h-3" />
              </button>
            )}
          </div>

          <div
            className="flex-1 overflow-auto p-1.5 touch-pan-x touch-pan-y"
            onTouchStart={handleTouchStart}
            onTouchMove={handleTouchMove}
            onTouchEnd={handleTouchEnd}
            onTouchCancel={handleTouchEnd}
          >
            <div
              className="mx-auto transition-[width] duration-200"
              style={{ width: `${Math.round(mapZoom * 100)}%` }}
            >
              <BoardGrid
                catalog={catalog}
                width={catalog.map.width}
                height={catalog.map.height}
                cells={catalog.map.cells}
                state={state}
                reachableCells={reachableCells}
                movePath={movePath}
                selectedTargetId={selectedTargetId}
                compact={!isTabletForced}
                onCellClick={onCellClick}
                onMonsterClick={(m) =>
                  onSelectTarget(selectedTargetId === m.id ? null : m.id)
                }
              />
            </div>
          </div>
        </section>

        {/* 2) 게임 카드형 캐릭터 정보창(↔ 인벤토리) + 하단 2단 커맨드 바 */}
        <section className={`flex-1 min-h-0 overflow-y-auto space-y-2.5 ${sheetSectionClass}`}>
          {error && (
            <div className="rounded-xl bg-rose-950/85 border border-rose-700 p-2 text-xs text-rose-200">
              {error}
            </div>
          )}

          {myHero && (
            <>
              <PlayerCharacterCard
                catalog={catalog}
                state={state}
                hero={myHero}
                isMyTurn={isMyTurn}
                busy={busy}
                onAction={onAction}
              />

              <PlayerCommandBar
                catalog={catalog}
                state={state}
                hero={myHero}
                selectedTargetId={selectedTargetId}
                onSelectTarget={onSelectTarget}
                onAction={onAction}
                busy={busy}
              />
            </>
          )}

          {/* 태블릿 전용: 동료 영웅 미니 현황 */}
          {allies.length > 0 && (
            <div className={`${showTabletExtrasClass} rpg-panel rounded-2xl p-3 space-y-2`}>
              <div className="text-xs font-bold text-amber-200 font-fantasy flex items-center gap-1.5">
                <Users className="w-3.5 h-3.5 text-emerald-400" /> 동료 영웅 현황
              </div>
              <div className="space-y-1.5">
                {allies.map((ally) => {
                  const hp = Math.max(0, ally.max_health - ally.damage);
                  const isAllyActive = state.active === ally.id;
                  const isAllyDone = doneSet.has(ally.id);
                  return (
                    <div
                      key={ally.id}
                      className={`rounded-lg px-2.5 py-1.5 border flex items-center justify-between gap-2 text-xs ${
                        isAllyActive
                          ? "bg-emerald-950/40 border-emerald-500/60"
                          : "rpg-card"
                      }`}
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <HeroPortrait heroId={ally.id} className="w-7 h-7 shrink-0" />
                        <span className="font-bold text-amber-50 font-fantasy truncate">
                          {heroShortKo(catalog, ally)}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 shrink-0 text-[11px] font-mono">
                        <span className="text-rose-300 flex items-center gap-0.5">
                          <Heart className="w-3 h-3" /> {hp}/{ally.max_health}
                        </span>
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] font-sans font-bold ${
                            ally.knocked_out
                              ? "bg-rose-950 text-rose-300"
                              : isAllyActive
                                ? "bg-emerald-900 text-emerald-200"
                                : isAllyDone
                                  ? "bg-stone-800 text-stone-400"
                                  : "bg-stone-900 text-amber-300/80"
                          }`}
                        >
                          {ally.knocked_out
                            ? "쓰러짐"
                            : isAllyActive
                              ? "진행 중"
                              : isAllyDone
                                ? "완료"
                                : "대기"}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </section>
      </div>

      {/* 게임 종료 시 플레이어 전용 승/패 화면 표시 (닫기로 페이지 종료) */}
      {state.phase === "ended" && myHero && !dismissedGameOver && (
        <PlayerGameOverModal
          catalog={catalog}
          state={state}
          hero={myHero}
          sessionId={sessionId}
          framed={framed}
          onDismiss={() => setDismissedGameOver(true)}
        />
      )}

      {/* 왼쪽 하단 Floating Button + 전황 연동 간이 룰 대화창 */}
      <ContextRuleChatDrawer
        catalog={catalog}
        state={state}
        heroId={heroId}
        selectedTargetId={selectedTargetId}
        framed={framed}
        isPreview={isPreview}
      />
    </div>
  );
};
