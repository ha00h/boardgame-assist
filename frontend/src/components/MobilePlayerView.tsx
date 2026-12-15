import React, { useMemo, useRef, useState } from "react";
import {
  Backpack,
  Crown,
  Heart,
  RotateCcw,
  Skull,
  Swords,
  Users,
  Wifi,
  WifiOff,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { heroNameKo, heroShortKo, type ReachableTarget } from "../lib/gameHelpers";
import type { GameState, StaticCatalog } from "../lib/types";
import { BoardGrid } from "./BoardGrid";
import { ContextRuleChatDrawer } from "./ContextRuleChatDrawer";
import { ITEM_KO } from "../lib/itemName";
import { HeroActionPanel } from "./HeroActionPanel";
import { HeroPortrait } from "./HeroPortrait";

export interface MobilePlayerViewProps {
  catalog: StaticCatalog;
  state: GameState;
  sessionId: number;
  heroId: string;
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
  /** 미리보기 프레임 내부용 레이아웃 */
  framed?: boolean;
  /** auto: 화면 크기에 따라 자동 전환 / mobile: 1단 모바일 고정 / tablet: 2단 태블릿 고정 */
  layoutMode?: "auto" | "mobile" | "tablet";
  isPreview?: boolean;
}

const LOOT_KO_MAP: Record<string, string> = {
  health_potion: "치유 물약",
  stamina_potion: "기력 물약",
  power_potion: "힘의 물약",
  fire_flask: "화염 플라스크",
  warding_talisman: "수호의 부적",
  treasure_chest: "보물 상자 (+50G)",
  wooden_shield: "나무 방패",
};

export const MobilePlayerView: React.FC<MobilePlayerViewProps> = ({
  catalog,
  state,
  sessionId,
  heroId,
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
  layoutMode = "auto",
  isPreview = false,
}) => {
  const [mapZoom, setMapZoom] = useState(1);
  const pinchRef = useRef<{ startDist: number; startZoom: number } | null>(null);
  const myHero = state.heroes[heroId];
  const isMyTurn = state.phase === "hero_turn" && state.active === heroId;

  const isTabletForced = layoutMode === "tablet";
  const isMobileForced = layoutMode === "mobile";

  const mauler = Object.values(state.monsters).find((m) => m.is_mauler);
  const maulerHp = mauler ? Math.max(0, mauler.max_health - mauler.damage) : 0;
  const maulerMax = mauler ? mauler.max_health : 0;

  const allies = useMemo(
    () => Object.values(state.heroes).filter((h) => h.id !== heroId),
    [state.heroes, heroId]
  );

  const myEquipDetails = useMemo(() => {
    if (!myHero) return [];
    const cls = catalog.classes.find((c) => c.id === myHero.class_id);
    const results: Array<{ id: string; name: string; note?: string }> = [];
    for (const eqId of myHero.equipment ?? []) {
      const found = cls?.starting_equipment.find((e) => e.id === eqId);
      const firstAbility = (
        found as
          | {
              abilities?: Array<{ text_ko?: string }>;
              surges?: Array<{ text_ko?: string }>;
              text_ko?: string;
            }
          | undefined
      );
      const note =
        firstAbility?.abilities?.[0]?.text_ko ||
        firstAbility?.surges?.[0]?.text_ko ||
        firstAbility?.text_ko;
      results.push({
        id: eqId,
        name: found?.name_ko || LOOT_KO_MAP[eqId] || eqId.replace(/_/g, " "),
        note,
      });
    }
    return results;
  }, [catalog.classes, myHero]);

  const myLoot = useMemo(() => {
    if (!myHero) return [];
    return [...(myHero.search_cards ?? []), ...(myHero.shop_cards ?? [])].map((raw: any) => {
      const id = typeof raw === "string" ? raw : String(raw?.id ?? raw?.card_id ?? raw ?? "");
      const base = (typeof raw === "object" && raw?.card) || id.split("#")[0];
      const flipped = typeof raw === "object" && raw?.flipped;
      return { id, flipped, name: (ITEM_KO[base] || LOOT_KO_MAP[base] || base.replace(/_/g, " ")) + (flipped ? " (사용함)" : "") };
    });
  }, [myHero]);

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
    ? "grid grid-cols-[1fr_360px] gap-3 p-3"
    : isMobileForced
      ? "flex flex-col"
      : "flex flex-col md:grid md:grid-cols-[1fr_360px] md:gap-3 md:p-3 max-w-[1440px] w-full mx-auto";

  const mapSectionClass = isTabletForced
    ? "h-full rounded-2xl border"
    : isMobileForced
      ? "h-[270px] border-b"
      : "h-[38vh] min-h-[240px] max-h-[360px] border-b md:h-full md:max-h-none md:rounded-2xl md:border";

  const sheetSectionClass = isTabletForced
    ? "p-0 pb-6"
    : isMobileForced
      ? "p-3 pb-16"
      : "p-3 pb-16 md:p-0 md:pb-6";

  const showTabletExtrasClass = isTabletForced
    ? "block"
    : isMobileForced
      ? "hidden"
      : "hidden md:block";

  const doneSet = new Set(state.done_heroes || []);

  return (
    <div
      className={`relative ${containerHeightClass} rpg-bg text-amber-50 flex flex-col overflow-hidden`}
    >
      {(state as any).defense_pending?.target === myHero?.id && (
        <div className="shrink-0 z-30 m-2 rpg-panel rounded-2xl p-3 text-center text-xs text-amber-200 space-y-2">
          <div>몬스터가 공격했어! 방어 주사위를 굴려줘.</div>
          <button type="button" onClick={() => onAction({ type: "defense_roll", hero: myHero?.id, dice: (myHero?.defense || []).map((c: string) => ({ die: c, face: Math.floor(Math.random()*6)+1 })) })}
            className="px-3 py-1.5 rounded bg-amber-700 text-amber-50 font-bold">방어 주사위 굴리기</button>
        </div>
      )}
      {/* 상단 내 영웅 전용 헤더 */}
      <header className="shrink-0 z-20 rpg-parchment-banner px-3.5 py-2 flex items-center justify-between gap-2.5">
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
            <div className="font-bold text-sm font-fantasy text-amber-50 truncate">
              {myHero ? heroNameKo(catalog, myHero) : "내 영웅"}
            </div>
          </div>

          {/* 태블릿용 퀘스트 목표 1줄 요약 바 */}
          <div
            className={`${showTabletExtrasClass} pl-3 ml-1 border-l border-amber-900/50`}
          >
            <div className="flex items-center gap-2 text-[11px]">
              <span className="px-2 py-0.5 rounded-md bg-stone-900/85 border border-purple-800/60 text-purple-200 flex items-center gap-1">
                <Crown className="w-3 h-3 text-amber-300" />
                마울러 {mauler ? `HP ${maulerHp}/${maulerMax}` : "처치됨!"}
              </span>
              <span className="px-2 py-0.5 rounded-md bg-stone-900/85 border border-rose-800/60 text-rose-200 flex items-center gap-1">
                <Skull className="w-3 h-3 text-rose-400" />
                탈출 {state.overlord_fatigue_tokens} / 5
              </span>
            </div>
          </div>
        </div>

        <div className="flex flex-col items-end gap-0.5 shrink-0">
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

      {/* 본문 */}
      <div className={`flex-1 min-h-0 ${bodyGridClass}`}>
        {/* 1) 확대·축소 전장 지도 */}
        <section
          className={`relative shrink-0 bg-stone-950/95 border-amber-900/50 ${mapSectionClass} overflow-hidden flex flex-col`}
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

        {/* 2) 내 캐릭터 시트 (+ 태블릿: 장비/아이템 & 동료 미니 현황) */}
        <section className={`flex-1 min-h-0 overflow-y-auto space-y-3 ${sheetSectionClass}`}>
          {error && (
            <div className="rounded-xl bg-rose-950/85 border border-rose-700 p-2.5 text-xs text-rose-200">
              {error}
            </div>
          )}

          {/* 내 캐릭터 시트 */}
          <div className="rpg-panel rounded-2xl p-3">
            <HeroActionPanel
              catalog={catalog}
              state={state}
              selectedHeroId={heroId}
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

          {/* 태블릿 전용 1: 내 장비 · 서지 능력 · 보유 아이템 */}
          <div className="rpg-panel rounded-2xl p-3 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-bold text-amber-200 font-fantasy flex items-center gap-1.5">
                <Swords className="w-3.5 h-3.5 text-amber-400" /> 내 장비 · 보유 아이템
              </span>
              <span className="text-[10px] text-stone-400">
                장비 {myEquipDetails.length} · 아이템 {myLoot.length}
              </span>
            </div>

            <div className="space-y-1.5">
              {myEquipDetails.map((eq) => (
                <div
                  key={eq.id}
                  className="rounded-lg rpg-card px-2.5 py-1.5 text-xs space-y-0.5"
                >
                  <div className="font-bold text-amber-100">{eq.name}</div>
                  {eq.note && (
                    <div className="text-[10px] text-amber-300/80 leading-snug">{eq.note}</div>
                  )}
                </div>
              ))}
            </div>

            <div className="flex flex-wrap gap-1.5 pt-1 border-t border-amber-900/35">
              {myLoot.length > 0 ? (
                myLoot.map((item, idx) => (
                  <span
                    key={`${item.id}-${idx}`}
                    className="px-2 py-0.5 rounded-lg bg-amber-950/85 border border-amber-500/60 text-[11px] font-semibold text-amber-200 flex items-center gap-1"
                  >
                    <Backpack className="w-3 h-3 text-amber-300" /> {item.name}
                    {myHero && isMyTurn && !(item as any).flipped && (
                      <button type="button" onClick={() => onAction({ type: "use_search_card", hero: myHero.id, card: item.id })}
                        className="ml-1 px-1.5 py-0.5 rounded bg-amber-700 hover:bg-amber-600 text-[10px] font-bold text-amber-50">사용</button>
                    )}
                  </span>
                ))
              ) : (
                <span className="text-[11px] text-stone-500">
                  수색으로 얻은 아이템이 여기에 표시됩니다.
                </span>
              )}
            </div>
          </div>

          {/* 태블릿 전용 2: 동료 영웅 미니 현황 */}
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
