import React, { useMemo, useState } from "react";
import {
  CheckSquare,
  Crosshair,
  Dices,
  Leaf,
  Play,
  Search,
  SkipForward,
  Sparkles,
  Square,
  Swords,
  X,
} from "lucide-react";
import { computeAttackAndLos, heroShortKo, monsterNameKo } from "../lib/gameHelpers";
import type { DiceFace, GameState, HeroState, StaticCatalog } from "../lib/types";

interface PlayerCommandBarProps {
  catalog: StaticCatalog;
  state: GameState;
  hero: HeroState;
  selectedTargetId: string | null;
  onSelectTarget: (id: string | null) => void;
  onAction: (action: Record<string, unknown>) => Promise<void>;
  busy: boolean;
}

const DIE_COLOR_BADGE: Record<string, string> = {
  blue: "bg-blue-600 text-white",
  red: "bg-red-600 text-white",
  yellow: "bg-amber-400 text-stone-950",
  brown: "bg-amber-800 text-white",
  gray: "bg-stone-400 text-stone-950",
  black: "bg-stone-900 text-white border border-stone-500",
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

export const PlayerCommandBar: React.FC<PlayerCommandBarProps> = ({
  catalog,
  state,
  hero,
  selectedTargetId,
  onSelectTarget,
  onAction,
  busy,
}) => {
  const [manualInput, setManualInput] = useState(false);
  const [showManualModal, setShowManualModal] = useState(false);
  const [weaponId, setWeaponId] = useState("");
  const [attackFaces, setAttackFaces] = useState<Record<number, number>>({});
  const [manualDefense, setManualDefense] = useState(false);
  const [defenseFaces, setDefenseFaces] = useState<Record<number, number>>({});
  const [selectedSurges, setSelectedSurges] = useState<string[]>([]);

  const isHeroPhase = state.phase === "hero_turn";
  const isMyTurn = isHeroPhase && state.active === hero.id;
  const isDone = (state.done_heroes || []).includes(hero.id);
  const actionsLeft = state.actions_left ?? 0;

  const monsters = Object.values(state.monsters);
  // 지도에서 명시적으로 선택한 대상만 사용 (미선택 시 null)
  const targetMonster = selectedTargetId ? state.monsters[selectedTargetId] || null : null;

  const attackLos = useMemo(
    () =>
      computeAttackAndLos(catalog, state, catalog.map.cells, {
        kind: "hero",
        id: hero.id,
      }),
    [catalog, state, hero.id]
  );

  const targetLosLine = useMemo(() => {
    if (!targetMonster || !attackLos) return null;
    return attackLos.losLines.find((l) => l.targetId === targetMonster.id) || null;
  }, [targetMonster, attackLos]);

  // 대상이 사거리 안에 있고 시야선(LOS)이 확보된 경우에만 공격 가능
  const canAttackTarget = Boolean(targetMonster && targetLosLine?.clear);
  const attackBlockReason = !targetMonster
    ? null
    : !targetLosLine
      ? "사거리 밖"
      : !targetLosLine.clear
        ? "시야 차단"
        : null;

  const weapons = useMemo(() => {
    const cls = catalog.classes.find((c) => c.id === hero.class_id);
    if (!cls) return [];
    return cls.starting_equipment.filter(
      (eq) =>
        eq.id &&
        hero.equipment.includes(eq.id) &&
        (eq.attack_type === "melee" || eq.attack_type === "ranged")
    );
  }, [catalog.classes, hero]);

  const activeWeapon = weapons.find((w) => w.id === weaponId) || weapons[0];
  const attackDiceColors = activeWeapon?.attack || ["blue"];
  const defenseDiceColors = targetMonster?.defense || [];

  const adjacentSearchToken = useMemo(() => {
    if (!hero.position) return null;
    return (
      (state.search_tokens || []).find(
        (t) =>
          Math.max(
            Math.abs(t.pos[0] - hero.position![0]),
            Math.abs(t.pos[1] - hero.position![1])
          ) <= 1
      ) || null
    );
  }, [hero.position, state.search_tokens]);

  const rollPreview = useMemo(() => {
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
  }, [attackDiceColors, defenseDiceColors, attackFaces, defenseFaces, catalog.dice]);

  const availableSurges = [
    ...(activeWeapon?.surges || []).map((s, idx) => ({
      id: s.id || `${activeWeapon?.id}:surge:${idx}`,
      label: s.text_ko || s.text || `무기 서지 #${idx + 1}`,
    })),
    { id: "recover_fatigue", label: "[서지] 피로 1 회복" },
  ];

  const handleQuickAttack = async () => {
    if (!targetMonster) return;
    if (manualInput) {
      setShowManualModal(true);
      return;
    }
    const dice = attackDiceColors.map((die) => ({
      die,
      face: Math.floor(Math.random() * 6) + 1,
    }));
    const defense = defenseDiceColors.map((die) => ({
      die,
      face: Math.floor(Math.random() * 6) + 1,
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

  const handleManualAttackSubmit = async () => {
    if (!targetMonster) return;
    const dice = attackDiceColors.map((die, idx) => ({
      die,
      face: attackFaces[idx] || (die === "blue" ? 4 : 6),
    }));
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
    setShowManualModal(false);
  };

  // 아직 내 차례를 시작하지 않았을 때
  if (isHeroPhase && !isMyTurn && !isDone) {
    return (
      <div className="space-y-2">
        <button
          type="button"
          disabled={busy || state.active !== null}
          onClick={() => onAction({ type: "start_turn", hero: hero.id })}
          className="w-full py-3 rounded-xl bg-gradient-to-b from-emerald-700 to-emerald-900 hover:from-emerald-600 hover:to-emerald-800 border border-emerald-400/60 disabled:opacity-40 font-bold text-sm text-amber-50 flex items-center justify-center gap-2 shadow-lg font-fantasy"
        >
          <Play className="w-4 h-4" />
          {state.active ? "동료 영웅 차례 진행 중..." : `${heroShortKo(catalog, hero)} 턴 시작`}
        </button>
      </div>
    );
  }

  // 쓰러진 상태일 때
  if (isMyTurn && hero.knocked_out) {
    return (
      <div className="space-y-2">
        <button
          type="button"
          disabled={busy}
          onClick={() =>
            onAction({
              type: "stand_up",
              hero: hero.id,
              dice: [
                { die: "red", face: Math.floor(Math.random() * 6) + 1 },
                { die: "red", face: Math.floor(Math.random() * 6) + 1 },
              ],
            })
          }
          className="w-full py-3 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-300/60 font-bold text-sm text-amber-50 font-fantasy shadow-lg"
        >
          일어서기 (빨강 주사위 2개 굴림)
        </button>
      </div>
    );
  }

  return (
    <>
      {/* 2단 커맨드 바: 상단 [수동 입력] [공격(2칸)] / 하단 [수색][휴식][턴 종료] 동일 3등분 */}
      <div className="space-y-2">
        {/* 1행: Col 1 = 수동 입력 체크박스, Col 2~3 = 공격 버튼 (휴식+턴 종료 폭) */}
        <div className="grid grid-cols-3 gap-2 items-stretch">
          <button
            type="button"
            onClick={() => setManualInput((v) => !v)}
            className={`rounded-xl border px-2 py-2.5 text-xs font-bold flex items-center justify-center gap-1.5 transition ${
              manualInput
                ? "bg-amber-950/75 border-amber-400/70 text-amber-100"
                : "bg-stone-950/85 border-amber-900/45 text-stone-300 hover:text-amber-100"
            }`}
          >
            {manualInput ? (
              <CheckSquare className="w-4 h-4 text-amber-400 shrink-0" />
            ) : (
              <Square className="w-4 h-4 text-stone-500 shrink-0" />
            )}
            <span>수동 입력</span>
          </button>

          <button
            type="button"
            disabled={busy || !isMyTurn || !canAttackTarget || actionsLeft <= 0}
            onClick={handleQuickAttack}
            title={
              !targetMonster
                ? "지도에서 공격할 대상을 먼저 선택하세요"
                : attackBlockReason
                  ? `${monsterNameKo(targetMonster)} — ${attackBlockReason}`
                  : `${monsterNameKo(targetMonster)} 공격`
            }
            className="col-span-2 py-2.5 px-3 rounded-xl bg-gradient-to-b from-rose-700 via-rose-800 to-rose-950 hover:from-rose-600 hover:to-rose-900 border border-rose-400/60 disabled:opacity-40 text-sm font-extrabold text-amber-50 flex items-center justify-center gap-1.5 shadow-lg font-fantasy tracking-wide transition"
          >
            <Swords className="w-4 h-4 text-amber-200 shrink-0" />
            <span>공격</span>
            {targetMonster && (
              <span className="text-[10px] font-sans font-semibold text-rose-200/90 truncate max-w-[130px]">
                ({monsterNameKo(targetMonster)}
                {attackBlockReason ? ` · ${attackBlockReason}` : ""})
              </span>
            )}
          </button>
        </div>

        {/* 2행: 수색 / 휴식 / 턴 종료 (동일 3등분 크기) */}
        <div className="grid grid-cols-3 gap-2">
          <button
            type="button"
            disabled={busy || !isMyTurn || !adjacentSearchToken || actionsLeft <= 0}
            onClick={() => {
              if (adjacentSearchToken) {
                onAction({ type: "search", hero: hero.id, pos: adjacentSearchToken.pos });
              }
            }}
            className="relative py-2.5 px-2 rounded-xl bg-gradient-to-b from-amber-700 to-amber-900 hover:from-amber-600 hover:to-amber-800 border border-amber-400/60 disabled:opacity-40 text-xs font-bold text-amber-50 flex flex-col items-center justify-center gap-0.5 shadow font-fantasy transition"
          >
            <span className="flex items-center gap-1">
              <Search className="w-3.5 h-3.5" /> 수색
            </span>
            {adjacentSearchToken && isMyTurn && actionsLeft > 0 && (
              <span className="text-[9px] font-sans font-bold px-1.5 rounded bg-amber-300 text-stone-950">
                수색 가능!
              </span>
            )}
          </button>

          <button
            type="button"
            disabled={busy || !isMyTurn || actionsLeft <= 0}
            onClick={() => onAction({ type: "rest", hero: hero.id })}
            className="py-2.5 px-2 rounded-xl bg-gradient-to-b from-emerald-700 to-emerald-950 hover:from-emerald-600 hover:to-emerald-900 border border-emerald-400/55 disabled:opacity-40 text-xs font-bold text-emerald-50 flex items-center justify-center gap-1 shadow font-fantasy transition"
          >
            <Leaf className="w-3.5 h-3.5 text-emerald-300" /> 휴식
          </button>

          <button
            type="button"
            disabled={busy || !isMyTurn}
            onClick={() => onAction({ type: "end_turn", hero: hero.id })}
            className={`py-2.5 px-2 rounded-xl border disabled:opacity-40 text-xs font-bold flex flex-col items-center justify-center gap-0.5 shadow font-fantasy transition ${
              isMyTurn && actionsLeft === 0
                ? "bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border-amber-300 text-amber-50 ring-2 ring-amber-400/60"
                : "bg-gradient-to-b from-stone-800 to-stone-950 hover:from-stone-700 hover:to-stone-900 border-amber-700/55 text-amber-100"
            }`}
          >
            <span className="flex items-center gap-1">
              <SkipForward className="w-3.5 h-3.5" /> 턴 종료
            </span>
            {isMyTurn && actionsLeft === 0 && (
              <span className="text-[9px] font-sans font-bold px-1.5 rounded bg-amber-300 text-stone-950">
                액션 완료
              </span>
            )}
          </button>
        </div>
      </div>

      {/* 수동 입력 체크 시 열리는 실물 주사위 눈 입력 모달 */}
      {showManualModal && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-3">
          <div className="rpg-panel border border-amber-500/60 rounded-2xl max-w-md w-full max-h-[88vh] overflow-y-auto p-4 space-y-3 shadow-2xl">
            <div className="flex items-center justify-between border-b border-amber-900/45 pb-2">
              <span className="font-bold text-sm text-rose-300 font-fantasy flex items-center gap-1.5">
                <Crosshair className="w-4 h-4" /> 수동 주사위 눈 입력
              </span>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => {
                    const nextAtk: Record<number, number> = {};
                    attackDiceColors.forEach((_, i) => {
                      nextAtk[i] = Math.floor(Math.random() * 6) + 1;
                    });
                    setAttackFaces(nextAtk);
                    setSelectedSurges([]);
                  }}
                  className="px-2 py-1 rounded-lg bg-stone-900 hover:bg-stone-800 border border-amber-700/60 text-[11px] font-semibold text-amber-300 flex items-center gap-1"
                >
                  <Dices className="w-3.5 h-3.5" /> 랜덤
                </button>
                <button
                  type="button"
                  onClick={() => setShowManualModal(false)}
                  className="p-1 rounded-lg hover:bg-stone-800 text-stone-400 hover:text-amber-100"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <select
                value={targetMonster?.id || ""}
                onChange={(e) => onSelectTarget(e.target.value || null)}
                className="bg-stone-950 border border-amber-900/50 rounded-lg px-2 py-1.5 text-xs text-amber-50"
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
                className="bg-stone-950 border border-amber-900/50 rounded-lg px-2 py-1.5 text-xs text-amber-50"
              >
                {weapons.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name_ko} ({w.attack_type === "ranged" ? "원거리" : "근접"})
                  </option>
                ))}
              </select>
            </div>

            {/* 공격 주사위 눈 선택 */}
            <div className="space-y-2">
              {attackDiceColors.map((color, idx) => {
                const faces = catalog.dice[color]?.faces || [];
                const picked = attackFaces[idx] || (color === "blue" ? 4 : 6);
                return (
                  <div key={`m-atk-${color}-${idx}`} className="space-y-1">
                    <span
                      className={`inline-block px-2 py-0.5 rounded text-[10px] font-bold ${
                        DIE_COLOR_BADGE[color] || "bg-stone-600"
                      }`}
                    >
                      {catalog.dice[color]?.name_ko || color}
                    </span>
                    <div className="grid grid-cols-3 gap-1">
                      {faces.map((f) => (
                        <button
                          key={f.face}
                          type="button"
                          onClick={() => setAttackFaces((p) => ({ ...p, [idx]: f.face }))}
                          className={`py-1 px-1.5 rounded-lg text-[11px] border transition ${
                            picked === f.face
                              ? "bg-gradient-to-b from-rose-700 to-rose-900 border-amber-300/80 text-amber-50 font-bold"
                              : "bg-stone-950 border-stone-800 text-stone-300 hover:border-amber-700/60"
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

            {/* 방어 주사위: AI 자동 굴림 기본 + 직접 입력 토글 */}
            {defenseDiceColors.length > 0 && (
              <div className="space-y-1.5">
                <div className="flex items-center justify-between rounded-lg bg-purple-950/40 border border-purple-500/35 px-2.5 py-1.5 text-[11px]">
                  <span className="text-purple-200 font-semibold">
                    {manualDefense ? "방어 주사위 직접 입력" : "방어: AI 군주 자동 굴림"}
                  </span>
                  <button
                    type="button"
                    onClick={() => setManualDefense((v) => !v)}
                    className="px-2 py-0.5 rounded bg-stone-900 border border-amber-800/60 text-[10px] text-amber-200"
                  >
                    {manualDefense ? "AI 자동" : "직접 입력"}
                  </button>
                </div>
                {manualDefense &&
                  defenseDiceColors.map((color, idx) => {
                    const faces = catalog.dice[color]?.faces || [];
                    const picked = defenseFaces[idx] || 1;
                    return (
                      <div key={`m-def-${color}-${idx}`} className="grid grid-cols-3 gap-1">
                        {faces.map((f) => (
                          <button
                            key={f.face}
                            type="button"
                            onClick={() => setDefenseFaces((p) => ({ ...p, [idx]: f.face }))}
                            className={`py-1 px-1.5 rounded-lg text-[11px] border ${
                              picked === f.face
                                ? "bg-amber-800 border-amber-300 text-amber-50 font-bold"
                                : "bg-stone-950 border-stone-800 text-stone-300"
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

            {/* 서지 선택 */}
            {!rollPreview.miss && rollPreview.surge > 0 && (
              <div className="space-y-1">
                <div className="text-[11px] text-amber-300 font-semibold flex items-center gap-1">
                  <Sparkles className="w-3 h-3" /> 서지 선택 ({selectedSurges.length}/
                  {rollPreview.surge})
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {availableSurges.map((s) => {
                    const checked = selectedSurges.includes(s.id);
                    return (
                      <button
                        key={s.id}
                        type="button"
                        onClick={() =>
                          setSelectedSurges((prev) =>
                            prev.includes(s.id)
                              ? prev.filter((x) => x !== s.id)
                              : prev.length < rollPreview.surge
                                ? [...prev, s.id]
                                : prev
                          )
                        }
                        className={`px-2 py-1 rounded-lg text-[11px] border ${
                          checked
                            ? "bg-amber-600 border-amber-300 text-white font-bold"
                            : "bg-stone-900 border-stone-700 text-stone-300"
                        }`}
                      >
                        {checked ? "✓ " : ""}
                        {s.label}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            <button
              type="button"
              disabled={busy || !targetMonster}
              onClick={handleManualAttackSubmit}
              className="w-full py-2.5 rounded-xl bg-gradient-to-b from-rose-700 to-rose-950 hover:from-rose-600 hover:to-rose-900 border border-rose-400/60 text-sm font-bold text-amber-50 font-fantasy shadow"
            >
              ⚔️ 공격 적용
            </button>
          </div>
        </div>
      )}
    </>
  );
};
