import React, { useMemo, useState } from "react";
import { Crosshair, Footprints, Heart, Play, RotateCcw, Search, Square } from "lucide-react";
import type { DiceFace, GameState, HeroState, StaticCatalog } from "../lib/types";

interface HeroActionPanelProps {
  catalog: StaticCatalog;
  state: GameState;
  selectedHeroId: string;
  onSelectHero?: (heroId: string) => void;
  movePath: [number, number][];
  onClearPath: () => void;
  selectedTargetId: string | null;
  onSelectTarget: (monsterId: string | null) => void;
  onAction: (action: Record<string, unknown>) => Promise<void>;
  busy: boolean;
}

const DIE_COLOR_BADGE: Record<string, string> = {
  blue: "bg-blue-600 text-white",
  red: "bg-red-600 text-white",
  yellow: "bg-amber-400 text-slate-950",
  brown: "bg-amber-800 text-white",
  gray: "bg-slate-400 text-slate-950",
  black: "bg-slate-900 text-white border border-slate-500",
};

function faceLabel(f: DiceFace): string {
  if (f.miss) return "X(빗나감)";
  const parts: string[] = [];
  if (f.range) parts.push(`사${f.range}`);
  if (f.damage) parts.push(`♥${f.damage}`);
  if (f.surge) parts.push(`⚡${f.surge}`);
  if (f.shield) parts.push(`🛡${f.shield}`);
  return parts.length ? parts.join(" ") : "빈눈";
}

export const HeroActionPanel: React.FC<HeroActionPanelProps> = ({
  catalog,
  state,
  selectedHeroId,
  onSelectHero,
  movePath,
  onClearPath,
  selectedTargetId,
  onSelectTarget,
  onAction,
  busy,
}) => {
  const hero: HeroState | undefined = state.heroes[selectedHeroId];
  const monsters = Object.values(state.monsters);
  const targetMonster = selectedTargetId ? state.monsters[selectedTargetId] : monsters[0];

  // 장착 무기 추출
  const weapons = useMemo(() => {
    if (!hero) return [];
    const cls = catalog.classes.find((c) => c.id === hero.class_id);
    if (!cls) return [];
    return cls.starting_equipment.filter(
      (eq) => hero.equipment.includes(eq.id) && (eq.attack_type === "melee" || eq.attack_type === "ranged")
    );
  }, [catalog.classes, hero]);

  const [weaponId, setWeaponId] = useState<string>("");
  const activeWeapon = weapons.find((w) => w.id === weaponId) || weapons[0];
  const attackDiceColors = activeWeapon?.attack || ["blue"];
  const defenseDiceColors = targetMonster?.defense || [];

  const [attackFaces, setAttackFaces] = useState<Record<number, number>>({});
  const [defenseFaces, setDefenseFaces] = useState<Record<number, number>>({});

  if (!hero) return null;
  const isHeroPhase = state.phase === "hero_turn";
  const isActive = isHeroPhase && state.active === hero.id;
  const isDone = (state.done_heroes || []).includes(hero.id);

  const handleAttack = async () => {
    if (!targetMonster) return;
    const dice = attackDiceColors.map((die, idx) => ({
      die,
      face: attackFaces[idx] || (die === "blue" ? 4 : 6),
    }));
    const defense = defenseDiceColors.map((die, idx) => ({
      die,
      face: defenseFaces[idx] || 1,
    }));
    await onAction({
      type: "attack",
      actor: hero.id,
      target: targetMonster.id,
      weapon: activeWeapon?.id,
      dice,
      defense,
    });
  };

  const handleStandUp = async () => {
    await onAction({
      type: "stand_up",
      hero: hero.id,
      dice: [
        { die: "red", face: 4 },
        { die: "red", face: 4 },
      ],
    });
  };

  return (
    <div className="space-y-4">
      {/* 영웅 선택 탭 */}
      {onSelectHero && (
        <div className="flex flex-wrap gap-1.5">
          {Object.values(state.heroes).map((h) => {
            const done = (state.done_heroes || []).includes(h.id);
            const active = state.active === h.id;
            return (
              <button
                key={h.id}
                type="button"
                onClick={() => onSelectHero(h.id)}
                className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition ${
                  selectedHeroId === h.id
                    ? "bg-indigo-600 border-indigo-400 text-white"
                    : "bg-slate-800 border-slate-700 text-slate-300 hover:bg-slate-700"
                }`}
              >
                {h.name.split(" ")[0]}
                {active && " (진행중)"}
                {done && " ✓"}
              </button>
            );
          })}
        </div>
      )}

      {/* 영웅 상태 카드 */}
      <div className="rounded-xl bg-slate-800/80 border border-slate-700 p-3 space-y-2">
        <div className="flex items-center justify-between">
          <div>
            <div className="font-bold text-sm text-white">{hero.name}</div>
            <div className="text-xs text-slate-400">
              속도 {hero.speed} · 위치 {hero.position ? `(${hero.position[0]}, ${hero.position[1]})` : "없음"}
              {hero.knocked_out ? " · 쓰러짐" : ""}
            </div>
          </div>
          {isActive && (
            <div className="text-right text-xs">
              <div className="text-emerald-300 font-bold">남은 행동 {state.actions_left}</div>
              <div className="text-cyan-300">이동 점수 {state.movement_points}</div>
            </div>
          )}
        </div>
        <div className="grid grid-cols-2 gap-2 text-xs">
          <div className="bg-slate-900/80 rounded-lg px-2.5 py-1.5 flex items-center justify-between">
            <span className="text-rose-400 flex items-center gap-1">
              <Heart className="w-3.5 h-3.5" /> 체력
            </span>
            <span className="font-bold">
              {hero.max_health - hero.damage} / {hero.max_health}
            </span>
          </div>
          <div className="bg-slate-900/80 rounded-lg px-2.5 py-1.5 flex items-center justify-between">
            <span className="text-amber-400">피로 / 기력</span>
            <span className="font-bold">
              {hero.fatigue} / {hero.stamina}
            </span>
          </div>
        </div>
      </div>

      {/* 턴 시작 / 종료 버튼 */}
      {isHeroPhase && !isActive && !isDone && (
        <button
          type="button"
          disabled={busy || state.active !== null}
          onClick={() => onAction({ type: "start_turn", hero: hero.id })}
          className="w-full py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 font-bold text-sm flex items-center justify-center gap-2"
        >
          <Play className="w-4 h-4" /> {hero.name.split(" ")[0]} 턴 시작
        </button>
      )}

      {isActive && hero.knocked_out && (
        <button
          type="button"
          disabled={busy}
          onClick={handleStandUp}
          className="w-full py-2.5 rounded-xl bg-amber-600 hover:bg-amber-500 font-bold text-sm"
        >
          일어서기 (Stand Up)
        </button>
      )}

      {isActive && !hero.knocked_out && (
        <div className="space-y-3">
          {/* 이동 */}
          <div className="rounded-xl bg-slate-800/70 border border-slate-700 p-3 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-bold text-cyan-300 flex items-center gap-1">
                <Footprints className="w-3.5 h-3.5" /> 이동 경로 (지도 칸 클릭)
              </span>
              {movePath.length > 0 && (
                <button
                  type="button"
                  onClick={onClearPath}
                  className="text-slate-400 hover:text-white flex items-center gap-1"
                >
                  <RotateCcw className="w-3 h-3" /> 초기화
                </button>
              )}
            </div>
            <div className="text-xs text-slate-300 min-h-[20px]">
              {movePath.length > 0
                ? movePath.map(([x, y]) => `(${x},${y})`).join(" → ")
                : "지도에서 이동할 인접 칸을 순서대로 클릭하세요."}
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={busy || movePath.length === 0}
                onClick={async () => {
                  await onAction({ type: "move", actor: hero.id, path: movePath });
                  onClearPath();
                }}
                className="flex-1 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 disabled:opacity-40 text-xs font-bold"
              >
                이동 실행 ({movePath.length}칸)
              </button>
              <button
                type="button"
                disabled={busy || hero.fatigue >= hero.stamina}
                onClick={() => onAction({ type: "gain_movement", actor: hero.id, fatigue: 1 })}
                className="px-3 py-2 rounded-lg bg-slate-700 hover:bg-slate-600 disabled:opacity-40 text-xs font-semibold"
              >
                피로+1 이동+1
              </button>
            </div>
          </div>

          {/* 공격 + 실물 주사위 눈 입력 */}
          <div className="rounded-xl bg-slate-800/70 border border-slate-700 p-3 space-y-2.5">
            <div className="font-bold text-xs text-rose-300 flex items-center gap-1">
              <Crosshair className="w-3.5 h-3.5" /> 공격 &amp; 실물 주사위 눈 입력
            </div>

            <div className="grid grid-cols-2 gap-2">
              <select
                value={targetMonster?.id || ""}
                onChange={(e) => onSelectTarget(e.target.value || null)}
                className="bg-slate-900 border border-slate-700 rounded-lg px-2 py-1.5 text-xs"
              >
                {monsters.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.is_mauler ? "★마울러" : m.name} ({m.id}) HP {m.max_health - m.damage}
                  </option>
                ))}
              </select>
              <select
                value={activeWeapon?.id || ""}
                onChange={(e) => setWeaponId(e.target.value)}
                className="bg-slate-900 border border-slate-700 rounded-lg px-2 py-1.5 text-xs"
              >
                {weapons.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name_ko} ({w.attack_type === "ranged" ? "원거리" : "근거리"})
                  </option>
                ))}
              </select>
            </div>

            {/* 공격 주사위 눈 선택 */}
            <div className="space-y-1">
              <div className="text-[11px] text-slate-400">공격 주사위</div>
              {attackDiceColors.map((color, idx) => {
                const faces = catalog.dice[color]?.faces || [];
                const picked = attackFaces[idx] || (color === "blue" ? 4 : 6);
                return (
                  <div key={`${color}-${idx}`} className="flex items-center gap-1.5 flex-wrap">
                    <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${DIE_COLOR_BADGE[color] || "bg-slate-600"}`}>
                      {catalog.dice[color]?.name_ko || color}
                    </span>
                    {faces.map((f) => (
                      <button
                        key={f.face}
                        type="button"
                        onClick={() => setAttackFaces((prev) => ({ ...prev, [idx]: f.face }))}
                        className={`px-1.5 py-0.5 rounded text-[10px] border transition ${
                          picked === f.face
                            ? "bg-rose-600 border-rose-300 text-white font-bold"
                            : "bg-slate-900 border-slate-700 text-slate-300 hover:bg-slate-700"
                        }`}
                      >
                        {faceLabel(f)}
                      </button>
                    ))}
                  </div>
                );
              })}
            </div>

            {/* 방어 주사위 눈 선택 */}
            {defenseDiceColors.length > 0 && (
              <div className="space-y-1">
                <div className="text-[11px] text-slate-400">대상 방어 주사위</div>
                {defenseDiceColors.map((color, idx) => {
                  const faces = catalog.dice[color]?.faces || [];
                  const picked = defenseFaces[idx] || 1;
                  return (
                    <div key={`def-${color}-${idx}`} className="flex items-center gap-1.5 flex-wrap">
                      <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${DIE_COLOR_BADGE[color] || "bg-slate-600"}`}>
                        {catalog.dice[color]?.name_ko || color}
                      </span>
                      {faces.map((f) => (
                        <button
                          key={f.face}
                          type="button"
                          onClick={() => setDefenseFaces((prev) => ({ ...prev, [idx]: f.face }))}
                          className={`px-1.5 py-0.5 rounded text-[10px] border transition ${
                            picked === f.face
                              ? "bg-indigo-600 border-indigo-300 text-white font-bold"
                              : "bg-slate-900 border-slate-700 text-slate-300 hover:bg-slate-700"
                          }`}
                        >
                          {faceLabel(f)}
                        </button>
                      ))}
                    </div>
                  );
                })}
              </div>
            )}

            <button
              type="button"
              disabled={busy || !targetMonster}
              onClick={handleAttack}
              className="w-full py-2 rounded-lg bg-rose-600 hover:bg-rose-500 disabled:opacity-40 text-xs font-bold"
            >
              공격 적용
            </button>
          </div>

          {/* 보조 행동 + 턴 종료 */}
          <div className="grid grid-cols-3 gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => onAction({ type: "rest", hero: hero.id })}
              className="py-2 rounded-lg bg-slate-700 hover:bg-slate-600 text-xs font-semibold"
            >
              휴식
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => onAction({ type: "search", hero: hero.id })}
              className="py-2 rounded-lg bg-amber-700/80 hover:bg-amber-600 text-xs font-semibold flex items-center justify-center gap-1"
            >
              <Search className="w-3.5 h-3.5" /> 수색
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => onAction({ type: "end_turn", hero: hero.id })}
              className="py-2 rounded-lg bg-slate-600 hover:bg-slate-500 text-xs font-bold flex items-center justify-center gap-1"
            >
              <Square className="w-3 h-3" /> 턴 종료
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
