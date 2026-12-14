import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Crown,
  Grid3X3,
  Image as ImageIcon,
  RotateCcw,
  Search,
  Shield,
  Skull,
  SlidersHorizontal,
  Trash2,
  Upload,
} from "lucide-react";
import { heroShortKo, monsterNameKo, monsterShortKo, type ReachableTarget } from "../lib/gameHelpers";
import {
  DEFAULT_MAP_OVERLAY,
  detectLocalMapImage,
  fileToCompressedDataUrl,
  loadMapOverlay,
  saveMapOverlay,
  type MapOverlayConfig,
} from "../lib/mapOverlay";
import type { GameState, HeroState, MapCell, MonsterState, StaticCatalog } from "../lib/types";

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

interface AreaLabel {
  key: string;
  label: string;
  cx: number;
  cy: number;
  colorClass: string;
}

function computeAreaLabels(cells: MapCell[]): AreaLabel[] {
  const specs: Array<{
    key: string;
    label: string;
    pred: (c: MapCell) => boolean;
    colorClass: string;
  }> = [
    { key: "fire_pit", label: "불구덩이", pred: (c) => c.fire_pit, colorClass: "text-rose-200/45" },
    { key: "wild_garden", label: "야생 정원", pred: (c) => c.wild_garden, colorClass: "text-lime-200/45" },
    { key: "entrance", label: "입구", pred: (c) => c.entrance, colorClass: "text-emerald-200/50" },
    { key: "exit", label: "탈출구", pred: (c) => c.exit, colorClass: "text-amber-200/65" },
  ];

  const out: AreaLabel[] = [];
  for (const s of specs) {
    const matched = cells.filter(s.pred);
    if (matched.length === 0) continue;
    const minX = Math.min(...matched.map((c) => c.x));
    const maxX = Math.max(...matched.map((c) => c.x));
    const minY = Math.min(...matched.map((c) => c.y));
    const maxY = Math.max(...matched.map((c) => c.y));
    out.push({
      key: s.key,
      label: s.label,
      cx: (minX + maxX + 1) / 2,
      cy: (minY + maxY + 1) / 2,
      colorClass: s.colorClass,
    });
  }
  return out;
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

  // 저장된 업로드 이미지가 없으면 frontend/public/maps/first_blood.* 자동 탐지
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
      updateOverlay({ imageUrl: dataUrl });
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

  const areaLabels = useMemo(() => computeAreaLabels(cells), [cells]);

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

  const hasImage = Boolean(overlay.imageUrl);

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

      // 외곽 벽 계산 (인접 칸이 맵 밖이면 두꺼운 던전/숲 외곽선)
      const wallTop = !cellMap.has(`${x},${y - 1}`);
      const wallRight = !cellMap.has(`${x + 1},${y}`);
      const wallBottom = !cellMap.has(`${x},${y + 1}`);
      const wallLeft = !cellMap.has(`${x - 1},${y}`);

      const wallColor = hasImage ? "border-amber-200/45" : "border-amber-200/35";
      const innerGrid = hasImage
        ? overlay.showGrid
          ? "border-white/15"
          : "border-transparent"
        : "border-slate-950/35";

      const borderClasses = [
        wallTop ? `border-t-2 ${wallColor}` : `border-t ${innerGrid}`,
        wallRight ? `border-r-2 ${wallColor}` : `border-r ${innerGrid}`,
        wallBottom ? `border-b-2 ${wallColor}` : `border-b ${innerGrid}`,
        wallLeft ? `border-l-2 ${wallColor}` : `border-l ${innerGrid}`,
      ].join(" ");

      const isOdd = (x + y) % 2 === 1;
      let bgClass = "";
      if (hasImage) {
        bgClass = "bg-transparent hover:bg-white/10";
        if (cell.exit && !reach) {
          bgClass = "bg-amber-400/15 hover:bg-amber-400/25";
        }
      } else {
        bgClass = isOdd
          ? "bg-stone-800/90 hover:bg-stone-700/90"
          : "bg-stone-800/75 hover:bg-stone-700/85";
        if (cell.water) {
          bgClass = isOdd
            ? "bg-sky-900/85 hover:bg-sky-800/85"
            : "bg-sky-950/90 hover:bg-sky-900/90";
        } else if (cell.exit) {
          bgClass = "bg-amber-950/80 hover:bg-amber-900/80";
        } else if (cell.entrance) {
          bgClass = "bg-emerald-950/75 hover:bg-emerald-900/75";
        } else if (cell.fire_pit) {
          bgClass = isOdd
            ? "bg-rose-950/65 hover:bg-rose-900/65"
            : "bg-stone-900/80 hover:bg-rose-950/75";
        } else if (cell.wild_garden) {
          bgClass = isOdd
            ? "bg-emerald-950/55 hover:bg-emerald-900/60"
            : "bg-lime-950/45 hover:bg-lime-900/55";
        }
      }

      if (reach && !hero && !monster) {
        bgClass = cell.water
          ? "bg-cyan-500/35 hover:bg-cyan-400/45 ring-1 ring-inset ring-cyan-200/80 cursor-pointer"
          : "bg-cyan-400/25 hover:bg-cyan-400/40 ring-1 ring-inset ring-cyan-300/75 cursor-pointer";
      }
      if (stepNo !== undefined) {
        bgClass = "bg-cyan-500/60 ring-2 ring-inset ring-cyan-200";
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
          className={`relative w-full h-full transition-colors focus:outline-none ${borderClasses} ${bgClass}`}
        >
          {/* 물결 효과 (기본 판타지 보드일 때만) */}
          {!hasImage && cell.water && (
            <span
              className="pointer-events-none absolute inset-0 opacity-30"
              style={{
                backgroundImage:
                  "radial-gradient(circle at 30% 35%, rgba(125,211,252,0.55) 0, transparent 45%), radial-gradient(circle at 75% 70%, rgba(56,189,248,0.45) 0, transparent 45%)",
              }}
            />
          )}

          {/* 불구덩이 은은한 불빛 (기본 판타지 보드일 때만) */}
          {!hasImage && cell.fire_pit && (
            <span
              className="pointer-events-none absolute inset-0 opacity-25"
              style={{
                backgroundImage:
                  "radial-gradient(circle at 50% 50%, rgba(251,113,133,0.45) 0, transparent 65%)",
              }}
            />
          )}

          {/* 좌표 (토글) */}
          {!compact && overlay.showCoords && (
            <span className="pointer-events-none absolute top-0.5 left-0.5 text-[8px] font-mono text-white/55 drop-shadow select-none">
              {x},{y}
            </span>
          )}

          {/* 도달 가능 이동 비용 배지 */}
          {reach && !hero && !monster && stepNo === undefined && (
            <span className="pointer-events-none absolute inset-0 flex items-center justify-center">
              <span className="w-5 h-5 rounded-full bg-slate-950/75 border border-cyan-300 text-[10px] font-extrabold text-cyan-200 shadow flex items-center justify-center">
                {reach.cost}
              </span>
            </span>
          )}

          {/* 수색 토큰 */}
          {hasToken && !hero && !monster && (
            <span className="pointer-events-none absolute inset-0 flex items-center justify-center">
              <span className="w-5 h-5 rounded-full bg-amber-500/90 border border-amber-200 text-slate-950 shadow flex items-center justify-center">
                <Search className="w-3 h-3" />
              </span>
            </span>
          )}
          {hasToken && (hero || monster) && (
            <Search className="pointer-events-none absolute top-0.5 right-0.5 w-3 h-3 text-amber-300 drop-shadow" />
          )}

          {/* 수동 경로 번호 */}
          {stepNo !== undefined && (
            <span className="pointer-events-none absolute inset-0 flex items-center justify-center text-xs font-extrabold text-white drop-shadow">
              {stepNo}
            </span>
          )}
        </button>
      );
    }
  }

  return (
    <div className="space-y-2">
      {/* 보드 상단 툴바 (맵 이미지 오버레이 / 좌표 토글) */}
      {!compact && (
        <div className="flex flex-wrap items-center justify-between gap-2 px-0.5">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowControls((v) => !v)}
              className={`px-2.5 py-1 rounded-lg text-xs font-semibold border flex items-center gap-1.5 transition ${
                showControls || hasImage
                  ? "bg-amber-950/70 border-amber-500/60 text-amber-200 hover:bg-amber-900/70"
                  : "bg-slate-900 border-slate-700 text-slate-300 hover:bg-slate-800"
              }`}
            >
              <ImageIcon className="w-3.5 h-3.5" />
              맵 이미지 {hasImage ? "적용됨" : "덧대기"}
              <SlidersHorizontal className="w-3 h-3 opacity-75" />
            </button>

            <button
              type="button"
              onClick={() => updateOverlay({ showCoords: !overlay.showCoords })}
              className={`px-2.5 py-1 rounded-lg text-xs border flex items-center gap-1 transition ${
                overlay.showCoords
                  ? "bg-slate-800 border-slate-500 text-slate-100"
                  : "bg-slate-900 border-slate-800 text-slate-400 hover:text-slate-200"
              }`}
            >
              <Grid3X3 className="w-3.5 h-3.5" /> 좌표 {overlay.showCoords ? "ON" : "OFF"}
            </button>
          </div>

          <span className="text-[11px] text-slate-500">
            {hasImage ? "실제 맵 이미지 오버레이 모드" : "판타지 보드 기본 모드"}
          </span>
        </div>
      )}

      {/* 맵 이미지 업로드 & 정렬(캘리브레이션) 패널 */}
      {!compact && showControls && (
        <div className="rounded-xl bg-slate-900/95 border border-slate-700/80 p-3 space-y-3 text-xs">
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
              className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-semibold flex items-center gap-1.5"
            >
              <Upload className="w-3.5 h-3.5" /> 이미지 파일 선택 (PNG/JPG/WEBP)
            </button>

            {hasImage && (
              <>
                <button
                  type="button"
                  onClick={() =>
                    updateOverlay({
                      offsetX: 0,
                      offsetY: 0,
                      scaleX: 100,
                      scaleY: 100,
                      opacity: 0.92,
                    })
                  }
                  className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 flex items-center gap-1"
                >
                  <RotateCcw className="w-3.5 h-3.5" /> 정렬 초기화
                </button>
                <button
                  type="button"
                  onClick={() => updateOverlay({ imageUrl: null })}
                  className="px-2.5 py-1.5 rounded-lg bg-rose-950/80 hover:bg-rose-900 text-rose-200 border border-rose-800 flex items-center gap-1"
                >
                  <Trash2 className="w-3.5 h-3.5" /> 기본 맵으로
                </button>
              </>
            )}
          </div>

          {uploadError && <div className="text-rose-400">{uploadError}</div>}

          {hasImage ? (
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-x-4 gap-y-2 pt-1 border-t border-slate-800">
              <label className="space-y-1">
                <div className="flex justify-between text-slate-300">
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
                <div className="flex justify-between text-slate-300">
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
                <div className="flex justify-between text-slate-300">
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
                <div className="flex justify-between text-slate-300">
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
                <div className="flex justify-between text-slate-300">
                  <span>이미지 밝기</span>
                  <span className="font-mono text-amber-300">
                    {Math.round(overlay.opacity * 100)}%
                  </span>
                </div>
                <input
                  type="range"
                  min={0.2}
                  max={1}
                  step={0.05}
                  value={overlay.opacity}
                  onChange={(e) => updateOverlay({ opacity: Number(e.target.value) })}
                  className="w-full accent-amber-400"
                />
              </label>

              <label className="flex items-center gap-2 text-slate-300 self-end pb-1 cursor-pointer">
                <input
                  type="checkbox"
                  checked={overlay.showGrid}
                  onChange={(e) => updateOverlay({ showGrid: e.target.checked })}
                  className="accent-amber-400"
                />
                <span>이미지 위 격자선 표시</span>
              </label>
            </div>
          ) : (
            <p className="text-[11px] text-slate-400">
              실물 보드판 사진이나 맵 이미지를 선택하면 격자 아래에 깔리고, 위치·크기를 슬라이더로 맞출 수
              있습니다. 또는 <code className="text-amber-300">frontend/public/maps/first_blood.png</code>
              에 파일을 두면 자동 로드됩니다(Git 커밋 제외).
            </p>
          )}
        </div>
      )}

      {/* 보드 본체 (배경 레이어 + 격자 레이어 + 구역 라벨 + 통합 원형/2x2 토큰 레이어) */}
      <div
        className="relative w-full overflow-hidden rounded-2xl border border-stone-700/80 shadow-2xl select-none"
        style={{
          aspectRatio: `${width} / ${height}`,
          background:
            "radial-gradient(circle at 50% 40%, #1c1917 0%, #0c0a09 100%)",
        }}
      >
        {/* 1) 실제 맵 배경 이미지 레이어 */}
        {overlay.imageUrl && (
          <img
            src={overlay.imageUrl}
            alt="First Blood 맵 배경"
            draggable={false}
            className="pointer-events-none absolute inset-0 w-full h-full object-fill"
            style={{
              opacity: overlay.opacity,
              transform: `translate(${overlay.offsetX}%, ${overlay.offsetY}%) scale(${
                overlay.scaleX / 100
              }, ${overlay.scaleY / 100})`,
              transformOrigin: "center center",
            }}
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

        {/* 3) 구역 워터마크 라벨 (기본 판타지 보드 모드에서만 은은하게 표시) */}
        {!hasImage && !compact && (
          <div className="pointer-events-none absolute inset-0 z-10">
            {areaLabels.map((a) => (
              <div
                key={a.key}
                style={{
                  left: `${(a.cx / width) * 100}%`,
                  top: `${(a.cy / height) * 100}%`,
                }}
                className={`absolute -translate-x-1/2 -translate-y-1/2 font-extrabold tracking-widest text-xs sm:text-sm uppercase drop-shadow ${a.colorClass}`}
              >
                {a.label}
              </div>
            ))}
          </div>
        )}

        {/* 4) 통합 토큰 레이어 (원형 영웅/몬스터 말 + 2×2 대형 보스 통합 렌더링) */}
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
                  className={`w-full h-full rounded-full flex flex-col items-center justify-center text-center shadow-lg transition-transform group-hover:scale-105 px-1 ${
                    m.is_mauler
                      ? "bg-gradient-to-b from-purple-600 to-purple-950 text-white border-2 border-amber-300"
                      : m.rank === "master"
                        ? "bg-gradient-to-b from-red-600 to-red-950 text-white border-2 border-red-300"
                        : "bg-gradient-to-b from-amber-600 to-amber-900 text-white border-2 border-amber-200/80"
                  } ${isTarget ? "ring-4 ring-rose-400/90 scale-105" : ""}`}
                >
                  {m.is_mauler && (
                    <Crown
                      className={`${isLarge ? "w-4 h-4" : "w-3 h-3"} text-amber-300 drop-shadow`}
                    />
                  )}
                  <span
                    className={`${
                      isLarge ? "text-[11px] sm:text-xs" : "text-[8px] sm:text-[9px]"
                    } font-extrabold leading-tight truncate max-w-full drop-shadow`}
                  >
                    {monsterShortKo(m)}
                  </span>
                  {isLarge && !compact && (
                    <span className="text-[9px] text-amber-200/90 font-mono">
                      HP {m.max_health - m.damage}/{m.max_health}
                    </span>
                  )}
                  {!compact && (
                    <div
                      className={`${
                        isLarge ? "w-4/5 h-1.5 mt-1" : "w-3/4 h-1 mt-0.5"
                      } bg-black/55 rounded-full overflow-hidden`}
                    >
                      <div className="h-full bg-amber-300" style={{ width: `${hpPct}%` }} />
                    </div>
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
                  className={`w-full h-full rounded-full flex flex-col items-center justify-center text-center shadow-lg px-0.5 ${
                    h.knocked_out
                      ? "bg-slate-800/95 text-slate-300 border-2 border-slate-500"
                      : isActive
                        ? "bg-gradient-to-b from-emerald-500 to-emerald-800 text-white border-2 border-emerald-200 ring-2 ring-emerald-400/70"
                        : "bg-gradient-to-b from-indigo-500 to-indigo-900 text-white border-2 border-indigo-200/80"
                  }`}
                >
                  {h.knocked_out ? (
                    <Skull className="w-3 h-3" />
                  ) : (
                    <Shield className="w-2.5 h-2.5 opacity-90" />
                  )}
                  <span className="text-[8px] sm:text-[9px] font-extrabold leading-tight truncate max-w-full drop-shadow">
                    {heroShortKo(catalog, h)}
                  </span>
                  {!compact && (
                    <div className="w-3/4 h-1 bg-black/55 rounded-full overflow-hidden mt-0.5">
                      <div className="h-full bg-rose-400" style={{ width: `${hpPct}%` }} />
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* 범례 */}
      <div className="flex flex-wrap gap-3 text-[11px] text-slate-400 px-1">
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded-full bg-cyan-500/50 border border-cyan-300 inline-block" /> 이동 가능(비용)
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded-full bg-emerald-500 border border-emerald-200 inline-block" /> 활성 영웅
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded-full bg-purple-700 border border-amber-300 inline-block" /> 에틴 마울러(2×2)
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded-full bg-red-700 border border-red-300 inline-block" /> 두목
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded-full bg-amber-700 border border-amber-200 inline-block" /> 부하
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded bg-sky-900 border border-sky-500 inline-block" /> 물(이동 2)
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded bg-amber-950 border border-amber-400 inline-block" /> 출구
        </span>
      </div>
    </div>
  );
};
