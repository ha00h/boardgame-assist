import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Crosshair,
  Crown,
  Flame,
  Grid3X3,
  Heart,
  Image as ImageIcon,
  RotateCcw,
  Search,
  Shield,
  Skull,
  SlidersHorizontal,
  Swords,
  Trash2,
  Upload,
} from "lucide-react";
import { heroShortKo, monsterNameKo, monsterShortKo, type ReachableTarget } from "../lib/gameHelpers";
import {
  detectLocalMapImage,
  fileToCompressedDataUrl,
  loadMapOverlay,
  saveMapOverlay,
  type MapOverlayConfig,
} from "../lib/mapOverlay";
import type { GameState, HeroState, MapCell, MonsterState, StaticCatalog } from "../lib/types";
import { FantasyBattlemap } from "./FantasyBattlemap";

interface BoardGridProps {
  catalog: StaticCatalog;
  width: number;
  height: number;
  cells: MapCell[];
  state: GameState;
  reachableCells?: Map<string, ReachableTarget>;
  movePath: [number, number][];
  selectedTargetId: string | null;
  onCellClick?: (x: number, y: number) => void;
  onMonsterClick?: (monster: MonsterState) => void;
  compact?: boolean;
}

function HeroEmblem({ archetype, knockedOut }: { archetype?: string; knockedOut: boolean }) {
  if (knockedOut) return <Skull className="w-3 h-3 text-stone-400" />;
  switch (archetype) {
    case "warrior":
      return <Swords className="w-3 h-3 text-amber-200 drop-shadow" />;
    case "scout":
      return <Crosshair className="w-3 h-3 text-emerald-200 drop-shadow" />;
    case "healer":
      return <Heart className="w-3 h-3 text-amber-200 drop-shadow" />;
    case "mage":
      return <Flame className="w-3 h-3 text-sky-200 drop-shadow" />;
    default:
      return <Shield className="w-3 h-3 text-amber-200 drop-shadow" />;
  }
}

export const BoardGrid: React.FC<BoardGridProps> = ({
  catalog,
  width,
  height,
  cells,
  state,
  reachableCells,
  movePath,
  selectedTargetId,
  onCellClick,
  onMonsterClick,
  compact = false,
}) => {
  const [overlay, setOverlay] = useState<MapOverlayConfig>(() => loadMapOverlay());
  const [showControls, setShowControls] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // 저장된 업로드 이미지가 없으면 frontend/public/maps/first_blood.* 자동 탐지 (선택적)
  useEffect(() => {
    if (overlay.imageUrl) return;
    let cancelled = false;
    detectLocalMapImage().then((found) => {
      if (!cancelled && found) {
        setOverlay((prev) => {
          if (prev.imageUrl) return prev;
          const next = { ...prev, imageUrl: found };
          saveMapOverlay(next);
          return next;
        });
      }
    });
    return () => {
      cancelled = true;
    };
  }, [overlay.imageUrl]);

  const updateOverlay = (patch: Partial<MapOverlayConfig>) => {
    setOverlay((prev) => {
      const next = { ...prev, ...patch };
      saveMapOverlay(next);
      return next;
    });
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadError(null);
    try {
      const dataUrl = await fileToCompressedDataUrl(file);
      updateOverlay({ imageUrl: dataUrl, showGrid: false });
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "이미지 불러오기 실패");
    } finally {
      e.target.value = "";
    }
  };

  const cellMap = useMemo(() => {
    const m = new Map<string, MapCell>();
    for (const c of cells) m.set(`${c.x},${c.y}`, c);
    return m;
  }, [cells]);

  const heroArchetypeById = useMemo(() => {
    const m = new Map<string, string>();
    for (const h of catalog.heroes) m.set(h.id, h.archetype);
    return m;
  }, [catalog.heroes]);

  const heroByPos = new Map<string, HeroState>();
  for (const h of Object.values(state.heroes)) {
    if (h.position) heroByPos.set(`${h.position[0]},${h.position[1]}`, h);
  }

  const monsterByPos = new Map<string, MonsterState>();
  for (const m of Object.values(state.monsters)) {
    const occupied = m.cells?.length ? m.cells : [m.position];
    for (const [cx, cy] of occupied) {
      monsterByPos.set(`${cx},${cy}`, m);
    }
  }

  const tokenSet = new Set(state.search_tokens.map((t) => `${t.pos[0]},${t.pos[1]}`));
  const pathIndex = new Map<string, number>();
  movePath.forEach(([x, y], idx) => pathIndex.set(`${x},${y}`, idx + 1));

  const hasCustomImage = Boolean(overlay.imageUrl);

  const gridItems: React.ReactNode[] = [];
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const key = `${x},${y}`;
      const cell = cellMap.get(key);
      if (!cell) {
        gridItems.push(<div key={key} className="w-full h-full pointer-events-none" />);
        continue;
      }

      const hero = heroByPos.get(key);
      const monster = monsterByPos.get(key);
      const hasToken = tokenSet.has(key);
      const stepNo = pathIndex.get(key);
      const reach = reachableCells?.get(key);

      let cellClass = "bg-transparent hover:bg-amber-200/10";
      if (hasCustomImage && overlay.showGrid) {
        cellClass += " border border-amber-100/12";
      }

      // 이동 가능 칸: 판타지 맵과 어우러지는 따뜻한 황금·에메랄드 룬 글로우
      if (reach && !hero && !monster) {
        cellClass = cell.water
          ? "bg-sky-400/25 hover:bg-sky-300/35 ring-1 ring-inset ring-sky-200/80 cursor-pointer"
          : "bg-amber-300/20 hover:bg-amber-300/35 ring-1 ring-inset ring-amber-300/75 cursor-pointer";
      }
      if (stepNo !== undefined) {
        cellClass = "bg-amber-400/45 ring-2 ring-inset ring-amber-200";
      }

      gridItems.push(
        <button
          key={key}
          type="button"
          onClick={() => {
            if (monster && onMonsterClick) {
              onMonsterClick(monster);
            } else if (onCellClick) {
              onCellClick(x, y);
            }
          }}
          title={`(${x}, ${y})${cell.water ? " · 물(이동2)" : ""}${cell.exit ? " · 출구" : ""}${
            reach ? ` · 이동 가능(비용 ${reach.cost})` : ""
          }${hero ? ` · ${heroShortKo(catalog, hero)}` : ""}${
            monster ? ` · ${monsterNameKo(monster)}` : ""
          }`}
          className={`relative w-full h-full transition-colors focus:outline-none ${cellClass}`}
        >
          {/* 좌표 (토글) */}
          {!compact && overlay.showCoords && (
            <span className="pointer-events-none absolute top-0.5 left-1 text-[8px] font-mono text-amber-100/65 drop-shadow select-none">
              {x},{y}
            </span>
          )}

          {/* 도달 가능 이동 비용 룬 배지 */}
          {reach && !hero && !monster && stepNo === undefined && (
            <span className="pointer-events-none absolute inset-0 flex items-center justify-center">
              <span
                className={`w-5 h-5 rounded-full text-[10px] font-extrabold shadow-md flex items-center justify-center border ${
                  cell.water
                    ? "bg-slate-950/85 border-sky-300 text-sky-200"
                    : "bg-stone-950/85 border-amber-300 text-amber-200"
                }`}
              >
                {reach.cost}
              </span>
            </span>
          )}

          {/* 수색 토큰 (엔틱 골드 메달) */}
          {hasToken && !hero && !monster && (
            <span className="pointer-events-none absolute inset-0 flex items-center justify-center">
              <span className="w-6 h-6 rounded-full bg-gradient-to-b from-amber-300 to-amber-700 border border-amber-100 text-stone-950 shadow-lg flex items-center justify-center">
                <Search className="w-3 h-3 stroke-[2.5]" />
              </span>
            </span>
          )}
          {hasToken && (hero || monster) && (
            <Search className="pointer-events-none absolute top-0.5 right-0.5 w-3 h-3 text-amber-300 drop-shadow" />
          )}

          {/* 수동 경로 번호 */}
          {stepNo !== undefined && (
            <span className="pointer-events-none absolute inset-0 flex items-center justify-center text-xs font-extrabold text-amber-50 drop-shadow">
              {stepNo}
            </span>
          )}
        </button>
      );
    }
  }

  return (
    <div className="space-y-2">
      {/* 보드 상단 툴바 */}
      {!compact && (
        <div className="flex flex-wrap items-center justify-between gap-2 px-0.5">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => updateOverlay({ showGrid: !overlay.showGrid })}
              className={`px-2.5 py-1 rounded-lg text-xs border flex items-center gap-1 transition ${
                overlay.showGrid
                  ? "bg-stone-800 border-amber-700/60 text-amber-100"
                  : "bg-stone-900 border-stone-800 text-stone-400 hover:text-stone-200"
              }`}
            >
              <Grid3X3 className="w-3.5 h-3.5" /> 격자 {overlay.showGrid ? "ON" : "OFF"}
            </button>

            <button
              type="button"
              onClick={() => updateOverlay({ showCoords: !overlay.showCoords })}
              className={`px-2.5 py-1 rounded-lg text-xs border flex items-center gap-1 transition ${
                overlay.showCoords
                  ? "bg-stone-800 border-amber-700/60 text-amber-100"
                  : "bg-stone-900 border-stone-800 text-stone-400 hover:text-stone-200"
              }`}
            >
              좌표 {overlay.showCoords ? "ON" : "OFF"}
            </button>

            <button
              type="button"
              onClick={() => setShowControls((v) => !v)}
              className={`px-2.5 py-1 rounded-lg text-xs font-semibold border flex items-center gap-1.5 transition ${
                showControls || hasCustomImage
                  ? "bg-amber-950/70 border-amber-600/60 text-amber-200 hover:bg-amber-900/70"
                  : "bg-stone-900 border-stone-800 text-stone-400 hover:text-stone-200"
              }`}
            >
              <ImageIcon className="w-3.5 h-3.5" />
              {hasCustomImage ? "커스텀 맵 적용됨" : "커스텀 배경"}
              <SlidersHorizontal className="w-3 h-3 opacity-75" />
            </button>
          </div>

          <span className="text-[11px] text-amber-200/50">
            {hasCustomImage ? "사용자 지도 적용 중" : "첫 피 · 전장 지도"}
          </span>
        </div>
      )}

      {/* 커스텀 배경 업로드 & 정렬 패널 (선택 기능) */}
      {!compact && showControls && (
        <div className="rounded-xl bg-stone-900/95 border border-amber-900/50 p-3 space-y-3 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept="image/png,image/jpeg,image/webp"
              onChange={handleFileChange}
              className="hidden"
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="px-3 py-1.5 rounded-lg bg-amber-700 hover:bg-amber-600 text-white font-semibold flex items-center gap-1.5"
            >
              <Upload className="w-3.5 h-3.5" /> 배경 이미지 선택
            </button>

            {hasCustomImage && (
              <>
                <button
                  type="button"
                  onClick={() =>
                    updateOverlay({
                      offsetX: 0,
                      offsetY: 0,
                      scaleX: 100,
                      scaleY: 100,
                      opacity: 0.96,
                    })
                  }
                  className="px-2.5 py-1.5 rounded-lg bg-stone-800 hover:bg-stone-700 text-stone-200 flex items-center gap-1"
                >
                  <RotateCcw className="w-3.5 h-3.5" /> 정렬 초기화
                </button>
                <button
                  type="button"
                  onClick={() => updateOverlay({ imageUrl: null, showGrid: true })}
                  className="px-2.5 py-1.5 rounded-lg bg-rose-950/80 hover:bg-rose-900 text-rose-200 border border-rose-800 flex items-center gap-1"
                >
                  <Trash2 className="w-3.5 h-3.5" /> 오리지널 판타지 맵으로
                </button>
              </>
            )}
          </div>

          {uploadError && <div className="text-rose-400">{uploadError}</div>}

          {hasCustomImage ? (
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-x-4 gap-y-2 pt-1 border-t border-stone-800">
              <label className="space-y-1">
                <div className="flex justify-between text-stone-300">
                  <span>가로 위치 (X)</span>
                  <span className="font-mono text-amber-300">{overlay.offsetX.toFixed(1)}%</span>
                </div>
                <input
                  type="range"
                  min={-30}
                  max={30}
                  step={0.5}
                  value={overlay.offsetX}
                  onChange={(e) => updateOverlay({ offsetX: Number(e.target.value) })}
                  className="w-full accent-amber-400"
                />
              </label>

              <label className="space-y-1">
                <div className="flex justify-between text-stone-300">
                  <span>세로 위치 (Y)</span>
                  <span className="font-mono text-amber-300">{overlay.offsetY.toFixed(1)}%</span>
                </div>
                <input
                  type="range"
                  min={-30}
                  max={30}
                  step={0.5}
                  value={overlay.offsetY}
                  onChange={(e) => updateOverlay({ offsetY: Number(e.target.value) })}
                  className="w-full accent-amber-400"
                />
              </label>

              <label className="space-y-1">
                <div className="flex justify-between text-stone-300">
                  <span>가로 확대 (W)</span>
                  <span className="font-mono text-amber-300">{overlay.scaleX.toFixed(1)}%</span>
                </div>
                <input
                  type="range"
                  min={50}
                  max={160}
                  step={0.5}
                  value={overlay.scaleX}
                  onChange={(e) => updateOverlay({ scaleX: Number(e.target.value) })}
                  className="w-full accent-amber-400"
                />
              </label>

              <label className="space-y-1">
                <div className="flex justify-between text-stone-300">
                  <span>세로 확대 (H)</span>
                  <span className="font-mono text-amber-300">{overlay.scaleY.toFixed(1)}%</span>
                </div>
                <input
                  type="range"
                  min={50}
                  max={160}
                  step={0.5}
                  value={overlay.scaleY}
                  onChange={(e) => updateOverlay({ scaleY: Number(e.target.value) })}
                  className="w-full accent-amber-400"
                />
              </label>

              <label className="space-y-1">
                <div className="flex justify-between text-stone-300">
                  <span>밝기</span>
                  <span className="font-mono text-amber-300">
                    {Math.round(overlay.opacity * 100)}%
                  </span>
                </div>
                <input
                  type="range"
                  min={0.3}
                  max={1}
                  step={0.05}
                  value={overlay.opacity}
                  onChange={(e) => updateOverlay({ opacity: Number(e.target.value) })}
                  className="w-full accent-amber-400"
                />
              </label>
            </div>
          ) : (
            <p className="text-[11px] text-stone-400">
              원하는 보드판 이미지를 불러와 격자 위치와 크기를 맞출 수 있습니다.
            </p>
          )}
        </div>
      )}

      {/* 보드 본체 (다크 우드 테이블 + 오리지널 판타지 배틀맵 + 인터랙션 격자 + 메달리온 토큰) */}
      <div
        className="relative w-full overflow-hidden rounded-2xl border border-amber-900/45 shadow-2xl select-none p-2 sm:p-3"
        style={{
          background:
            "radial-gradient(circle at 50% 42%, #231c16 0%, #130f0c 72%, #0a0806 100%)",
        }}
      >
        <div
          className="relative w-full"
          style={{ aspectRatio: `${width} / ${height}` }}
        >
          {/* 1) 배경 맵 아트: 커스텀 이미지 또는 오리지널 판타지 배틀맵 */}
          {overlay.imageUrl ? (
            <img
              src={overlay.imageUrl}
              alt="커스텀 맵 배경"
              draggable={false}
              onError={() => updateOverlay({ imageUrl: null, showGrid: true })}
              className="pointer-events-none absolute inset-0 w-full h-full object-fill drop-shadow-[0_12px_20px_rgba(0,0,0,0.85)]"
              style={{
                opacity: overlay.opacity,
                filter: "contrast(1.12) saturate(1.14)",
                transform: `translate(${overlay.offsetX}%, ${overlay.offsetY}%) scale(${
                  overlay.scaleX / 100
                }, ${overlay.scaleY / 100})`,
                transformOrigin: "center center",
              }}
            />
          ) : (
            <FantasyBattlemap
              width={width}
              height={height}
              cells={cells}
              showGrid={overlay.showGrid}
            />
          )}

          {/* 2) 인터랙티브 격자 레이어 */}
          <div
            className="relative z-10 grid w-full h-full"
            style={{
              gridTemplateColumns: `repeat(${width}, minmax(0, 1fr))`,
              gridTemplateRows: `repeat(${height}, minmax(0, 1fr))`,
            }}
          >
            {gridItems}
          </div>

          {/* 3) 통합 다크-판타지 메달리온 토큰 레이어 */}
          <div className="pointer-events-none absolute inset-0 z-20">
            {/* 몬스터 토큰 */}
            {Object.values(state.monsters).map((m) => {
              const occupied = m.cells?.length ? m.cells : [m.position];
              const minX = Math.min(...occupied.map((p) => p[0]));
              const maxX = Math.max(...occupied.map((p) => p[0]));
              const minY = Math.min(...occupied.map((p) => p[1]));
              const maxY = Math.max(...occupied.map((p) => p[1]));
              const spanX = maxX - minX + 1;
              const spanY = maxY - minY + 1;
              const isLarge = spanX > 1 || spanY > 1;
              const isTarget = m.id === selectedTargetId;
              const hpPct = Math.max(0, ((m.max_health - m.damage) / m.max_health) * 100);

              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => onMonsterClick && onMonsterClick(m)}
                  title={`${monsterNameKo(m)} (HP ${m.max_health - m.damage}/${m.max_health})`}
                  style={{
                    left: `${(minX / width) * 100}%`,
                    top: `${(minY / height) * 100}%`,
                    width: `${(spanX / width) * 100}%`,
                    height: `${(spanY / height) * 100}%`,
                  }}
                  className="pointer-events-auto absolute p-1 flex items-center justify-center group focus:outline-none"
                >
                  <div
                    className={`relative w-full h-full rounded-full overflow-hidden flex flex-col items-center justify-end text-center transition-transform group-hover:scale-105 ${
                      m.is_mauler
                        ? "bg-stone-950 text-amber-100 border-2 border-amber-300 shadow-[0_6px_18px_rgba(0,0,0,0.85),0_0_16px_rgba(245,158,11,0.35)]"
                        : m.rank === "master"
                          ? "bg-gradient-to-b from-red-900 via-red-950 to-stone-950 text-amber-100 border-2 border-amber-400/90 shadow-[0_4px_12px_rgba(0,0,0,0.85)] justify-center px-1"
                          : "bg-gradient-to-b from-amber-900 via-stone-900 to-stone-950 text-amber-100 border-2 border-amber-500/75 shadow-[0_4px_10px_rgba(0,0,0,0.8)] justify-center px-1"
                    } ${isTarget ? "ring-4 ring-rose-400/90 scale-105" : ""}`}
                  >
                    {m.is_mauler ? (
                      <>
                        <img
                          src="/assets/monsters/ettin_mauler.jpg"
                          alt="에틴 마울러"
                          draggable={false}
                          className="absolute inset-0 w-full h-full object-cover"
                        />
                        <div className="relative z-10 w-full bg-gradient-to-t from-black/90 via-black/65 to-transparent pt-3 pb-1.5 px-1.5 flex flex-col items-center">
                          <div className="flex items-center gap-0.5">
                            <Crown className="w-3.5 h-3.5 text-amber-300 drop-shadow" />
                            <span className="text-[11px] sm:text-xs font-extrabold leading-tight drop-shadow">
                              {monsterShortKo(m)}
                            </span>
                          </div>
                          {!compact && (
                            <>
                              <span className="text-[9px] text-amber-200/90 font-mono">
                                HP {m.max_health - m.damage}/{m.max_health}
                              </span>
                              <div className="w-4/5 h-1.5 mt-0.5 bg-black/75 rounded-full overflow-hidden border border-white/15">
                                <div
                                  className="h-full bg-gradient-to-r from-rose-500 to-amber-400"
                                  style={{ width: `${hpPct}%` }}
                                />
                              </div>
                            </>
                          )}
                        </div>
                      </>
                    ) : (
                      <>
                        <Skull
                          className={`${isLarge ? "w-4 h-4" : "w-2.5 h-2.5"} text-amber-300/85`}
                        />
                        <span className="text-[8px] sm:text-[9px] font-extrabold leading-tight truncate max-w-full drop-shadow">
                          {monsterShortKo(m)}
                        </span>
                        {!compact && (
                          <div className="w-3/4 h-1 mt-0.5 bg-black/70 rounded-full overflow-hidden border border-white/10">
                            <div
                              className="h-full bg-gradient-to-r from-rose-500 to-amber-400"
                              style={{ width: `${hpPct}%` }}
                            />
                          </div>
                        )}
                      </>
                    )}
                  </div>
                </button>
              );
            })}

            {/* 영웅 토큰 */}
            {Object.values(state.heroes).map((h) => {
              if (!h.position) return null;
              const [hx, hy] = h.position;
              const isActive = state.active === h.id;
              const hpPct = Math.max(0, ((h.max_health - h.damage) / h.max_health) * 100);
              const archetype = heroArchetypeById.get(h.id);

              return (
                <div
                  key={h.id}
                  title={`${heroShortKo(catalog, h)} (HP ${h.max_health - h.damage}/${h.max_health})`}
                  style={{
                    left: `${(hx / width) * 100}%`,
                    top: `${(hy / height) * 100}%`,
                    width: `${(1 / width) * 100}%`,
                    height: `${(1 / height) * 100}%`,
                  }}
                  className="pointer-events-none absolute p-0.5 flex items-center justify-center"
                >
                  <div
                    className={`relative w-full h-full rounded-full overflow-hidden flex flex-col items-center justify-end text-center ${
                      h.knocked_out
                        ? "bg-stone-900 text-stone-400 border-2 border-stone-500 shadow-md grayscale"
                        : isActive
                          ? "bg-stone-950 text-amber-50 border-2 border-amber-300 ring-2 ring-emerald-400/85 shadow-[0_0_16px_rgba(52,211,153,0.55)]"
                          : "bg-stone-950 text-amber-50 border-2 border-amber-200/80 shadow-[0_4px_12px_rgba(0,0,0,0.85)]"
                    }`}
                  >
                    <img
                      src={`/assets/heroes/${h.id}.jpg`}
                      alt={heroShortKo(catalog, h)}
                      draggable={false}
                      className="absolute inset-0 w-full h-full object-cover"
                    />
                    <div className="relative z-10 w-full bg-gradient-to-t from-black/90 via-black/60 to-transparent pt-2 pb-0.5 px-0.5 flex flex-col items-center">
                      <span className="text-[8px] sm:text-[9px] font-extrabold leading-tight truncate max-w-full drop-shadow">
                        {heroShortKo(catalog, h)}
                      </span>
                      {!compact && (
                        <div className="w-3/4 h-1 bg-black/75 rounded-full overflow-hidden mt-0.5">
                          <div
                            className="h-full bg-gradient-to-r from-emerald-400 to-lime-300"
                            style={{ width: `${hpPct}%` }}
                          />
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* 범례 */}
      <div className="flex flex-wrap gap-3 text-[11px] text-stone-400 px-1">
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded-full bg-amber-400/35 border border-amber-300 inline-block" /> 이동 가능(비용)
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded-full bg-emerald-800 border border-amber-300 inline-block" /> 활성 영웅
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded-full bg-purple-950 border border-amber-300 inline-block" /> 에틴 마울러(2×2)
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded-full bg-red-950 border border-amber-400 inline-block" /> 두목
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded-full bg-amber-900 border border-amber-500 inline-block" /> 부하
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded bg-sky-800 border border-sky-400 inline-block" /> 물(이동 2)
        </span>
      </div>
    </div>
  );
};
