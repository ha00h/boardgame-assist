import React, { useMemo, useState } from "react";
import {
  Crosshair,
  Dices,
  Footprints,
  Heart,
  Play,
  RotateCcw,
  Search,
  Sparkles,
  Square,
  Zap,
} from "lucide-react";
import {
  conditionNameKo,
  heroNameKo,
  heroShortKo,
  monsterNameKo,
} from "../lib/gameHelpers";
import type { DiceFace, GameState, HeroState, StaticCatalog } from "../lib/types";

interface HeroActionPanelProps {
  catalog: StaticCatalog;
  state: GameState;
  selectedHeroId: string;
  onSelectHero?: (heroId: string) => void;
  oneClickMove: boolean;
  onToggleOneClickMove: () => void;
  reachableCount: number;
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

const DIE_COLOR_KO: Record<string, string> = {
  blue: "파랑 주사위",
  red: "빨강 주사위",
  yellow: "노랑 주사위",
  brown: "갈색 방어",
  gray: "회색 방어",
  black: "검정 방어",
};

function faceLabel(f: DiceFace): string {
  if (f.miss) return "X 빗나감";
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
  oneClickMove,
  onToggleOneClickMove,
  reachableCount,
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

  const weapons = useMemo(() => {
    if (!hero) return [];
    const cls = catalog.classes.find((c) => c.id === hero.class_id);
    if (!cls) return [];
    return cls.starting_equipment.filter(
      (eq) =>
        hero.equipment.includes(eq.id) &&
        (eq.attack_type === "melee" || eq.attack_type === "ranged")
    );
  }, [catalog.classes, hero]);

  const [weaponId, setWeaponId] = useState<string>("");
  const activeWeapon = weapons.find((w) => w.id === weaponId) || weapons[0];
  const attackDiceColors = activeWeapon?.attack || ["blue"];
  const defenseDiceColors = targetMonster?.defense || [];

  const [attackFaces, setAttackFaces] = useState<Record<number, number>>({});
  const [defenseFaces, setDefenseFaces] = useState<Record<number, number>>({});
  const [manualDefense, setManualDefense] = useState(false);
  const [selectedSurges, setSelectedSurges] = useState<string[]>([]);

  if (!hero) return null;
  const isHeroPhase = state.phase === "hero_turn";
  const isActive = isHeroPhase && state.active === hero.id;
  const isDone = (state.done_heroes || []).includes(hero.id);
  const hpLeft = Math.max(0, hero.max_health - hero.damage);

  // 선택된 주사위 눈 합계 미리보기
  const rollPreview = (() => {
    let miss = false;
    let dmg = 0;
    let rng = 0;
    let surge = 0;
    let shield = 0;
    attackDiceColors.forEach((color, idx) => {
      const fNo = attackFaces[idx] || (color === "blue" ? 4 : 6);
      const f = catalog.dice[color]?.faces.find((x) => x.face === fNo);
      if (!f) return;
      if (f.miss) miss = true;
      dmg += f.damage || 0;
      rng += f.range || 0;
      surge += f.surge || 0;
    });
    defenseDiceColors.forEach((color, idx) => {
      const fNo = defenseFaces[idx] || 1;
      const f = catalog.dice[color]?.faces.find((x) => x.face === fNo);
      if (f) shield += f.shield || 0;
    });
    return { miss, dmg, rng, surge, shield };
  })();

  const availableSurges = [
    ...(activeWeapon?.surges || []).map((s, idx) => ({
      id: s.id || `${activeWeapon?.id}:surge:${idx}`,
      label: s.text_ko || s.text || `무기 서지 #${idx + 1}`,
    })),
    { id: "recover_fatigue", label: "[서지] 피로 1 회복" },
  ];

  const rollRandomDice = () => {
    try { navigator.vibrate?.([40, 30, 40]); } catch {}
    const nextAtk: Record<number, number> = {};
    attackDiceColors.forEach((_, idx) => {
      nextAtk[idx] = Math.floor(Math.random() * 6) + 1;
    });
    setAttackFaces(nextAtk);
    if (manualDefense) {
      const nextDef: Record<number, number> = {};
      defenseDiceColors.forEach((_, idx) => {
        nextDef[idx] = Math.floor(Math.random() * 6) + 1;
      });
      setDefenseFaces(nextDef);
    }
    setSelectedSurges([]);
  };

  const toggleSurge = (id: string) => {
    setSelectedSurges((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= rollPreview.surge) return prev;
      return [...prev, id];
    });
  };

  const handleAttack = async () => {
    if (!targetMonster) return;
    const dice = attackDiceColors.map((die, idx) => ({
      die,
      face: attackFaces[idx] || (die === "blue" ? 4 : 6),
    }));
    // 기본값: AI 군주가 방어 주사위를 자동 굴림 (직접 입력 토글 시 플레이어 입력값 사용)
    const defense = defenseDiceColors.map((die, idx) => ({
      die,
      face: manualDefense ? defenseFaces[idx] || 1 : Math.floor(Math.random() * 6) + 1,
    }));
    const payload: Record<string, unknown> = {
      type: "attack",
      actor: hero.id,
      target: targetMonster.id,
      weapon: activeWeapon?.id,
      dice,
      defense,
    };
    if (!rollPreview.miss && selectedSurges.length > 0) {
      payload.surges = selectedSurges.slice(0, rollPreview.surge);
    }
    await onAction(payload);
    setSelectedSurges([]);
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
    <div className="space-y-3.5">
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
                    ? "bg-gradient-to-b from-amber-700 to-amber-900 border-amber-400/70 text-amber-50 shadow"
                    : "bg-stone-900/90 border-amber-900/40 text-stone-300 hover:border-amber-600/60 hover:text-amber-100"
                }`}
              >
                {heroShortKo(catalog, h)}
                {active && " (진행중)"}
                {done && " ✓"}
              </button>
            );
          })}
        </div>
      )}

      {/* 영웅 상태 카드 (완전 한글 + 시각 바) */}
      <div className="rounded-xl rpg-card p-3 space-y-2.5">
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="font-bold text-sm text-amber-100 font-fantasy">{heroNameKo(catalog, hero)}</div>
            <div className="text-[11px] text-stone-400">
              속도 {hero.speed} · 위치{" "}
              {hero.position ? `(${hero.position[0]}, ${hero.position[1]})` : "쓰러짐"}
            </div>
          </div>
          {isActive && (
            <div className="text-right text-xs">
              <div className="text-emerald-300 font-bold">남은 행동 {state.actions_left}회</div>
              <div className="text-cyan-300">이동 점수 {state.movement_points}</div>
            </div>
          )}
        </div>

        {/* 체력 / 피로 프로그레스 바 */}
        <div className="grid grid-cols-2 gap-2 text-xs">
          <div className="bg-stone-950/90 border border-amber-900/30 rounded-lg p-2 space-y-1">
            <div className="flex items-center justify-between">
              <span className="text-rose-400 flex items-center gap-1 font-semibold">
                <Heart className="w-3.5 h-3.5" /> 체력
              </span>
              <span className="font-bold">
                {hpLeft} / {hero.max_health}
              </span>
            </div>
            <div className="h-1.5 bg-stone-800 rounded-full overflow-hidden">
              <div
                className="h-full bg-rose-500 transition-all"
                style={{ width: `${(hpLeft / hero.max_health) * 100}%` }}
              />
            </div>
          </div>
          <div className="bg-stone-950/90 border border-amber-900/30 rounded-lg p-2 space-y-1">
            <div className="flex items-center justify-between">
              <span className="text-amber-400 flex items-center gap-1 font-semibold">
                <Zap className="w-3.5 h-3.5" /> 피로
              </span>
              <span className="font-bold">
                {hero.fatigue} / {hero.stamina}
              </span>
            </div>
            <div className="h-1.5 bg-stone-800 rounded-full overflow-hidden">
              <div
                className="h-full bg-amber-400 transition-all"
                style={{ width: `${(hero.fatigue / hero.stamina) * 100}%` }}
              />
            </div>
          </div>
        </div>

        {hero.conditions.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {hero.conditions.map((c) => (
              <span
                key={c}
                className="px-2 py-0.5 rounded-full bg-rose-950 border border-rose-700 text-rose-200 text-[10px] font-bold"
              >
                상태: {conditionNameKo(catalog, c)}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* 턴 시작 버튼 */}
      {isHeroPhase && !isActive && !isDone && (
        <button
          type="button"
          disabled={busy || state.active !== null}
          onClick={() => onAction({ type: "start_turn", hero: hero.id })}
          className="w-full py-2.5 rounded-xl bg-gradient-to-b from-emerald-700 to-emerald-900 hover:from-emerald-600 hover:to-emerald-800 border border-emerald-400/50 disabled:opacity-40 font-bold text-sm text-amber-50 flex items-center justify-center gap-2 shadow font-fantasy tracking-wide"
        >
          <Play className="w-4 h-4" /> {heroShortKo(catalog, hero)} 턴 시작
        </button>
      )}

      {isActive && hero.knocked_out && (
        <button
          type="button"
          disabled={busy}
          onClick={handleStandUp}
          className="w-full py-2.5 rounded-xl bg-amber-600 hover:bg-amber-500 font-bold text-sm"
        >
          일어서기 (빨강 주사위 2개)
        </button>
      )}

      {isActive && !hero.knocked_out && (
        <div className="space-y-3">
          {/* 이동 패널 (1클릭 자동 경로) */}
          <div className="rounded-xl rpg-card p-3 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-bold text-amber-300 flex items-center gap-1">
                <Footprints className="w-3.5 h-3.5" /> 이동 (갈 수 있는 칸 {reachableCount}곳)
              </span>
              <button
                type="button"
                onClick={onToggleOneClickMove}
                className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                  oneClickMove
                    ? "bg-amber-900/70 border-amber-400 text-amber-200"
                    : "bg-slate-900 border-slate-700 text-slate-400"
                }`}
              >
                {oneClickMove ? "1클릭 바로 이동 ON" : "수동 경로 찍기"}
              </button>
            </div>
            <div className="text-[11px] text-slate-300">
              {oneClickMove
                ? "보드의 황금색 칸을 1번 클릭하면 최단 경로로 바로 이동합니다."
                : movePath.length > 0
                  ? movePath.map(([x, y]) => `(${x},${y})`).join(" → ")
                  : "보드에서 이동할 칸을 순서대로 클릭하세요."}
            </div>
            <div className="flex gap-2">
              {!oneClickMove && (
                <>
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
                  {movePath.length > 0 && (
                    <button
                      type="button"
                      onClick={onClearPath}
                      className="px-2.5 py-2 rounded-lg bg-slate-700 text-xs"
                      title="경로 초기화"
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                    </button>
                  )}
                </>
              )}
              <button
                type="button"
                disabled={busy || hero.fatigue >= hero.stamina}
                onClick={() => onAction({ type: "gain_movement", actor: hero.id, fatigue: 1 })}
                className={`${oneClickMove ? "w-full" : ""} px-3 py-1.5 rounded-lg bg-stone-900/90 hover:bg-stone-800 border border-amber-900/50 disabled:opacity-40 text-xs font-semibold text-amber-100`}
              >
                피로 +1 받고 이동력 +1 추가
              </button>
            </div>
          </div>

          {/* 공격 & 실물 주사위 눈 + 서지 */}
          <div className="rounded-xl rpg-card p-3 space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="font-bold text-xs text-rose-300 font-fantasy flex items-center gap-1">
                <Crosshair className="w-3.5 h-3.5" /> 공격 &amp; 주사위 눈 입력
              </span>
              <button
                type="button"
                onClick={rollRandomDice}
                className="px-2 py-1 rounded-lg bg-stone-950/90 hover:bg-stone-800 border border-amber-700/60 text-[11px] font-semibold text-amber-300 flex items-center gap-1"
              >
                <Dices className="w-3.5 h-3.5" /> 랜덤 굴리기
              </button>
            </div>

            <ol className="text-[11px] text-amber-200/80 space-y-0.5 list-decimal list-inside">
              <li>공격할 몬스터와 무기를 고른다</li>
              <li>주사위를 굴리고 나온 눈을 선택한다 (랜덤 굴리기도 가능)</li>
              <li>서지가 나오면 쓸 서지 능력을 고른다</li>
              <li>공격 버튼으로 확정한다. 수색은 수색 토큰 옆에서 수색 버튼을 누른다</li>
            </ol>
            <div className="grid grid-cols-2 gap-2">
              <select
                value={targetMonster?.id || ""}
                onChange={(e) => onSelectTarget(e.target.value || null)}
                className="bg-stone-950/90 border border-amber-900/50 rounded-lg px-2 py-1.5 text-xs text-amber-50"
              >
                {monsters.map((m) => (
                  <option key={m.id} value={m.id}>
                    {monsterNameKo(m)} (HP {m.max_health - m.damage}/{m.max_health})
                  </option>
                ))}
              </select>
              <select
                value={activeWeapon?.id || ""}
                onChange={(e) => {
                  setWeaponId(e.target.value);
                  setSelectedSurges([]);
                }}
                className="bg-stone-950/90 border border-amber-900/50 rounded-lg px-2 py-1.5 text-xs text-amber-50"
              >
                {weapons.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name_ko} ({w.attack_type === "ranged" ? "원거리" : "근거리"})
                  </option>
                ))}
              </select>
            </div>

            {/* 공격 주사위 */}
            <div className="space-y-1.5">
              <div className="text-[11px] text-slate-400">공격 주사위 눈 선택</div>
              {attackDiceColors.map((color, idx) => {
                const faces = catalog.dice[color]?.faces || [];
                const picked = attackFaces[idx] || (color === "blue" ? 4 : 6);
                return (
                  <div key={`${color}-${idx}`} className="space-y-1">
                    <span
                      className={`inline-block px-2 py-0.5 rounded text-[10px] font-bold ${
                        DIE_COLOR_BADGE[color] || "bg-slate-600"
                      }`}
                    >
                      {catalog.dice[color]?.name_ko || DIE_COLOR_KO[color] || color}
                    </span>
                    <div className="grid grid-cols-3 gap-1">
                      {faces.map((f) => (
                        <button
                          key={f.face}
                          type="button"
                          onClick={() => setAttackFaces((prev) => ({ ...prev, [idx]: f.face }))}
                          className={`py-1 px-1.5 rounded-lg text-[11px] border transition ${
                            picked === f.face
                              ? "bg-gradient-to-b from-rose-700 to-rose-900 border-amber-300/80 text-amber-50 font-bold shadow"
                              : "bg-stone-950/90 border-stone-800 text-stone-300 hover:border-amber-700/60"
                          }`}
                        >
                          {faceLabel(f)}
                        </button>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* 대상 방어 주사위: 기본은 AI 군주가 공용 화면에서 자동 굴림 */}
            {defenseDiceColors.length > 0 && (
              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2 rounded-lg bg-purple-950/40 border border-purple-500/35 px-2.5 py-1.5 text-[11px]">
                  <span className="text-purple-200 font-semibold">
                    {manualDefense
                      ? "방어 주사위 직접 입력 중"
                      : "방어 주사위: AI 군주가 공용 화면에서 자동 굴림"}
                  </span>
                  <button
                    type="button"
                    onClick={() => setManualDefense((v) => !v)}
                    className="shrink-0 px-2 py-0.5 rounded bg-stone-900 hover:bg-stone-800 border border-amber-800/60 text-[10px] text-amber-200 font-semibold"
                  >
                    {manualDefense ? "AI 자동 굴림" : "직접 입력"}
                  </button>
                </div>

                {manualDefense &&
                  defenseDiceColors.map((color, idx) => {
                    const faces = catalog.dice[color]?.faces || [];
                    const picked = defenseFaces[idx] || 1;
                    return (
                      <div key={`def-${color}-${idx}`} className="space-y-1">
                        <span
                          className={`inline-block px-2 py-0.5 rounded text-[10px] font-bold ${
                            DIE_COLOR_BADGE[color] || "bg-slate-600"
                          }`}
                        >
                          {catalog.dice[color]?.name_ko || DIE_COLOR_KO[color] || color}
                        </span>
                        <div className="grid grid-cols-3 gap-1">
                          {faces.map((f) => (
                            <button
                              key={f.face}
                              type="button"
                              onClick={() =>
                                setDefenseFaces((prev) => ({ ...prev, [idx]: f.face }))
                              }
                              className={`py-1 px-1.5 rounded-lg text-[11px] border transition ${
                                picked === f.face
                                  ? "bg-gradient-to-b from-amber-700 to-stone-900 border-amber-300/80 text-amber-50 font-bold shadow"
                                  : "bg-stone-950/90 border-stone-800 text-stone-300 hover:border-amber-700/60"
                              }`}
                            >
                              {faceLabel(f)}
                            </button>
                          ))}
                        </div>
                      </div>
                    );
                  })}
              </div>
            )}

            {/* 합계 미리보기 & 서지 선택 */}
            <div className="rounded-lg bg-stone-950/90 border border-amber-900/50 px-2.5 py-2 text-[11px] flex items-center justify-between">
              {rollPreview.miss ? (
                <span className="text-rose-400 font-bold">X 눈 — 공격 빗나감!</span>
              ) : (
                <span className="text-stone-200">
                  내 공격: <b className="text-rose-300">♥{rollPreview.dmg}</b> · 사거리{" "}
                  <b>{rollPreview.rng}</b> · <b className="text-amber-300">⚡{rollPreview.surge}</b>
                  {manualDefense ? (
                    <>
                      {" "}
                      vs <b className="text-sky-300">🛡{rollPreview.shield}</b>
                    </>
                  ) : (
                    <span className="text-purple-300 ml-1">· 방어는 AI 굴림</span>
                  )}
                </span>
              )}
            </div>

            {!rollPreview.miss && rollPreview.surge > 0 && (
              <div className="space-y-1">
                <div className="text-[11px] text-amber-300 font-semibold flex items-center gap-1">
                  <Sparkles className="w-3 h-3" /> 서지 선택 ({selectedSurges.length}/{rollPreview.surge})
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {availableSurges.map((s) => {
                    const checked = selectedSurges.includes(s.id);
                    return (
                      <button
                        key={s.id}
                        type="button"
                        onClick={() => toggleSurge(s.id)}
                        className={`px-2 py-1 rounded-lg text-[11px] border transition ${
                          checked
                            ? "bg-amber-600 border-amber-300 text-white font-bold"
                            : "bg-slate-900 border-slate-700 text-slate-300 hover:bg-slate-700"
                        }`}
                      >
                        {checked ? "✓ " : ""}{s.label}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            <button
              type="button"
              disabled={busy || !targetMonster}
              onClick={handleAttack}
              className="w-full py-2.5 rounded-lg bg-gradient-to-b from-rose-700 to-rose-950 hover:from-rose-600 hover:to-rose-900 border border-rose-400/50 disabled:opacity-40 text-xs font-bold text-amber-50 shadow font-fantasy tracking-wide"
            >
              ⚔️ 공격 적용
            </button>
          </div>

          <div className="text-[11px] text-amber-200/90 bg-stone-950/70 border border-amber-900/40 rounded-lg px-2 py-1.5">
            {(hero as any).actions_left === 0 ? "남은 행동이 없어. 턴을 종료해줘." : "공격·이동·수색·아이템 사용 중 하나를 골라줘. 수색은 토큰 옆에서 가능해."}
          </div>
          {/* 보조 행동 + 턴 종료 */}
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => onAction({ type: "rest", hero: hero.id })}
              className="py-2 rounded-lg bg-stone-900/90 hover:bg-stone-800 border border-amber-900/50 text-xs font-semibold text-amber-100"
            >
              휴식
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                const tok = (state.search_tokens || []).find(
                  (t: any) => hero.position && Math.max(Math.abs(t.pos[0]-hero.position[0]), Math.abs(t.pos[1]-hero.position[1])) <= 1
                );
                if (tok) onAction({ type: "search", hero: hero.id, pos: tok.pos });
                else onAction({ type: "search", hero: hero.id, pos: hero.position });
              }}
              className="py-2 rounded-lg bg-gradient-to-b from-amber-700 to-amber-900 hover:from-amber-600 hover:to-amber-800 border border-amber-400/50 text-xs font-semibold text-amber-50 flex items-center justify-center gap-1"
            >
              <Search className="w-3.5 h-3.5" /> 수색
            </button>
            <button
              type="button"
              disabled={busy || (hero as any).heroic_feat_used}
              onClick={() => onAction({ type: "use_heroic_feat", hero: hero.id, dice: { red: [Math.floor(Math.random()*6)+1, Math.floor(Math.random()*6)+1] } })}
              className="py-2 rounded-lg bg-gradient-to-b from-violet-700 to-violet-950 hover:from-violet-600 border border-violet-400/50 disabled:opacity-40 text-xs font-bold text-amber-50"
            >
              {(hero as any).heroic_feat_used ? "위업 사용됨" : "영웅 위업"}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => onAction({ type: "end_turn", hero: hero.id })}
              className="py-2 rounded-lg bg-stone-800 hover:bg-stone-700 border border-stone-600 text-xs font-bold text-amber-100 flex items-center justify-center gap-1"
            >
              <Square className="w-3 h-3" /> 턴 종료
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
