import React from "react";
import { Crown, Search, Shield, Skull } from "lucide-react";
import type { GameState, HeroState, MapCell, MonsterState } from "../lib/types";

interface BoardGridProps {
  width: number;
  height: number;
  cells: MapCell[];
  state: GameState;
  movePath: [number, number][];
  selectedTargetId: string | null;
  onCellClick?: (x: number, y: number) => void;
  onMonsterClick?: (monster: MonsterState) => void;
  compact?: boolean;
}

export const BoardGrid: React.FC<BoardGridProps> = ({
  width,
  height,
  cells,
  state,
  movePath,
  selectedTargetId,
  onCellClick,
  onMonsterClick,
  compact = false,
}) => {
  const cellMap = new Map<string, MapCell>();
  for (const c of cells) cellMap.set(`${c.x},${c.y}`, c);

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

  const gridItems: React.ReactNode[] = [];
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const key = `${x},${y}`;
      const cell = cellMap.get(key);
      if (!cell) {
        gridItems.push(<div key={key} className="aspect-square" />);
        continue;
      }

      const hero = heroByPos.get(key);
      const monster = monsterByPos.get(key);
      const hasToken = tokenSet.has(key);
      const stepNo = pathIndex.get(key);
      const isMonsterOrigin = monster && monster.position[0] === x && monster.position[1] === y;
      const isTarget = monster && monster.id === selectedTargetId;

      let bg = "bg-slate-800/80 border-slate-700/70";
      if (cell.water) bg = "bg-sky-950/90 border-sky-600/70";
      else if (cell.exit) bg = "bg-amber-950/70 border-amber-500/80 border-dashed";
      else if (cell.entrance) bg = "bg-emerald-950/60 border-emerald-600/60";
      else if (cell.fire_pit) bg = "bg-rose-950/40 border-rose-800/50";
      else if (cell.wild_garden) bg = "bg-lime-950/35 border-lime-800/50";

      if (stepNo !== undefined) {
        bg = "bg-cyan-900/80 border-cyan-400 ring-1 ring-cyan-400";
      }
      if (isTarget) {
        bg += " ring-2 ring-red-400";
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
          title={`(${x}, ${y})${cell.water ? " 물(이동2)" : ""}${cell.exit ? " 출구" : ""}${
            hero ? ` · ${hero.name}` : ""
          }${monster ? ` · ${monster.name}(${monster.id})` : ""}`}
          className={`relative aspect-square rounded border text-left transition hover:brightness-125 ${bg} ${
            compact ? "p-0.5" : "p-1"
          }`}
        >
          <span className="absolute top-0.5 left-1 text-[8px] text-slate-500 select-none">
            {x},{y}
          </span>

          {cell.exit && !monster && !hero && (
            <span className="absolute bottom-0.5 right-0.5 text-[8px] font-bold text-amber-400">
              EXIT
            </span>
          )}

          {hasToken && (
            <Search className="absolute top-0.5 right-0.5 w-3 h-3 text-amber-300" />
          )}

          {stepNo !== undefined && (
            <span className="absolute inset-0 flex items-center justify-center text-xs font-extrabold text-cyan-200">
              {stepNo}
            </span>
          )}

          {hero && (
            <div
              className={`absolute inset-1 rounded flex flex-col items-center justify-center text-center shadow ${
                hero.knocked_out
                  ? "bg-slate-700/80 text-slate-300 border border-slate-500"
                  : state.active === hero.id
                    ? "bg-emerald-600 text-white ring-2 ring-emerald-300"
                    : "bg-indigo-600/90 text-white"
              }`}
            >
              {hero.knocked_out ? (
                <Skull className="w-3.5 h-3.5" />
              ) : (
                <Shield className="w-3 h-3 opacity-80" />
              )}
              <span className="text-[9px] font-bold leading-tight truncate max-w-full px-0.5">
                {hero.name.split(" ")[0]}
              </span>
              {!compact && (
                <span className="text-[8px] opacity-90">
                  {hero.max_health - hero.damage}/{hero.max_health}
                </span>
              )}
            </div>
          )}

          {monster && (
            <div
              className={`absolute inset-1 rounded flex flex-col items-center justify-center text-center shadow ${
                monster.is_mauler
                  ? "bg-purple-700/95 text-white border border-amber-300"
                  : monster.rank === "master"
                    ? "bg-red-700/95 text-white border border-red-300"
                    : "bg-amber-700/90 text-white border border-amber-300/60"
              }`}
            >
              {monster.is_mauler && isMonsterOrigin && (
                <Crown className="w-3 h-3 text-amber-300" />
              )}
              {isMonsterOrigin ? (
                <>
                  <span className="text-[9px] font-bold leading-tight truncate max-w-full px-0.5">
                    {monster.is_mauler ? "마울러" : monster.name.slice(0, 3)}
                  </span>
                  {!compact && (
                    <span className="text-[8px] opacity-90">
                      {monster.max_health - monster.damage}/{monster.max_health}
                    </span>
                  )}
                </>
              ) : (
                <span className="text-[8px] opacity-70">2×2</span>
              )}
            </div>
          )}
        </button>
      );
    }
  }

  return (
    <div className="space-y-2">
      <div
        className="grid gap-1 bg-slate-900/90 p-2 rounded-xl border border-slate-800 shadow-inner"
        style={{ gridTemplateColumns: `repeat(${width}, minmax(0, 1fr))` }}
      >
        {gridItems}
      </div>
      <div className="flex flex-wrap gap-3 text-[11px] text-slate-400 px-1">
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded bg-emerald-600 inline-block" /> 활성 영웅
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded bg-indigo-600 inline-block" /> 영웅
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded bg-purple-700 border border-amber-300 inline-block" /> 마울러(2×2)
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded bg-red-700 inline-block" /> 두목 몬스터
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded bg-amber-700 inline-block" /> 부하 몬스터
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded bg-sky-950 border border-sky-600 inline-block" /> 물(이동 2)
        </span>
        <span className="flex items-center gap-1">
          <span className="w-3 h-3 rounded bg-amber-950 border border-amber-500 border-dashed inline-block" /> 출구
        </span>
      </div>
    </div>
  );
};
