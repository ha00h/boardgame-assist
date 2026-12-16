import React, { useMemo, useState } from "react";
import { Crown, Dices, Shield, Skull, Sparkles, Swords } from "lucide-react";
import { heroNameKo, monsterNameKo } from "../lib/gameHelpers";
import type { DiceFace, GameState, HeroState, StaticCatalog } from "../lib/types";
import { HeroPortrait } from "./HeroPortrait";

export interface DefensePendingInfo {
  attacker?: string;
  target?: string;
  attack_dice?: Array<{ die: string; face: number }>;
}

interface DefenseRollModalProps {
  catalog: StaticCatalog;
  state: GameState;
  hero: HeroState;
  pending: DefensePendingInfo;
  busy: boolean;
  onSubmit: (dice: Array<{ die: string; face: number }>) => Promise<void>;
}

const DIE_COLOR_STYLE: Record<string, string> = {
  blue: "bg-blue-600 border-blue-300 text-white",
  red: "bg-red-700 border-red-300 text-white",
  yellow: "bg-amber-400 border-amber-200 text-stone-950",
  brown: "bg-amber-800 border-amber-400 text-amber-50",
  gray: "bg-stone-400 border-stone-200 text-stone-950",
  black: "bg-stone-950 border-stone-400 text-amber-100",
};

const DIE_NAME_KO: Record<string, string> = {
  blue: "파랑",
  red: "빨강",
  yellow: "노랑",
  brown: "갈색",
  gray: "회색",
  black: "검정",
};

function faceLabel(f?: DiceFace): string {
  if (!f) return "?";
  if (f.miss) return "X 빗나감";
  const parts: string[] = [];
  if (f.range) parts.push(`사${f.range}`);
  if (f.damage) parts.push(`♥${f.damage}`);
  if (f.surge) parts.push(`⚡${f.surge}`);
  if (f.shield) parts.push(`🛡${f.shield}`);
  return parts.length ? parts.join(" ") : "빈눈";
}

/**
 * CombatClashModal(공격용 전투 주사위 대결 팝업)과 동일한 2단 VS 레이아웃을 재사용하는 방어 주사위 팝업:
 * - 좌측: 공격자(몬스터) + 굴려진 공격 주사위
 * - 중앙: VS 메달리온
 * - 우측: 방어자(내 영웅) + 랜덤 굴림 / 수동 입력 → 결과 화면 유지 후 '확인' 클릭 시 제출·닫힘
 */
export const DefenseRollModal: React.FC<DefenseRollModalProps> = ({
  catalog,
  state,
  hero,
  pending,
  busy,
  onSubmit,
}) => {
  const [manualOpen, setManualOpen] = useState(false);
  const [defenseFaces, setDefenseFaces] = useState<Record<number, number>>({});
  const [rolling, setRolling] = useState(false);
  const [resolvedDice, setResolvedDice] = useState<Array<{ die: string; face: number }> | null>(
    null
  );

  const attackerMonster = pending.attacker ? state.monsters[pending.attacker] : null;
  const attackerName = attackerMonster ? monsterNameKo(attackerMonster) : "어둠의 군세";
  const attackerIsMauler = Boolean(attackerMonster?.is_mauler);
  const defenseDiceColors = hero.defense || [];

  const incoming = useMemo(() => {
    const raw = pending.attack_dice || [];
    let dmg = 0;
    let rng = 0;
    let surge = 0;
    let miss = false;
    const dice = raw.map(({ die, face }) => {
      const f = catalog.dice[die]?.faces.find((x) => x.face === face);
      if (f?.miss) miss = true;
      dmg += f?.damage || 0;
      rng += f?.range || 0;
      surge += f?.surge || 0;
      return { die, face, label: faceLabel(f) };
    });
    return { dice, dmg, rng, surge, miss };
  }, [pending.attack_dice, catalog.dice]);

  const activeDefenseList = useMemo(() => {
    if (resolvedDice) {
      return resolvedDice.map(({ die, face }) => {
        const f = catalog.dice[die]?.faces.find((x) => x.face === face);
        return { die, face, label: faceLabel(f), shield: f?.shield || 0 };
      });
    }
    return defenseDiceColors.map((die, idx) => {
      const face = defenseFaces[idx] || 1;
      const f = catalog.dice[die]?.faces.find((x) => x.face === face);
      return { die, face, label: faceLabel(f), shield: f?.shield || 0 };
    });
  }, [resolvedDice, defenseDiceColors, defenseFaces, catalog.dice]);

  const totalShield = useMemo(
    () => activeDefenseList.reduce((sum, d) => sum + d.shield, 0),
    [activeDefenseList]
  );

  const finalDamage = incoming.miss ? 0 : Math.max(0, incoming.dmg - totalShield);

  const handleRandomRoll = () => {
    if (rolling || resolvedDice) return;
    setManualOpen(false);
    setRolling(true);
    const rolled = defenseDiceColors.map((die) => ({
      die,
      face: Math.floor(Math.random() * 6) + 1,
    }));
    window.setTimeout(() => {
      setRolling(false);
      setResolvedDice(rolled);
    }, 550);
  };

  const handleManualLock = () => {
    const chosen = defenseDiceColors.map((die, idx) => ({
      die,
      face: defenseFaces[idx] || 1,
    }));
    setManualOpen(false);
    setResolvedDice(chosen);
  };

  const handleConfirmClose = async () => {
    if (!resolvedDice) return;
    await onSubmit(resolvedDice);
  };

  const isResultStage = resolvedDice !== null;

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4">
      <div className="rpg-panel border border-amber-500/65 rounded-2xl max-w-xl w-full max-h-[90vh] overflow-y-auto shadow-[0_24px_64px_rgba(0,0,0,0.9)]">
        {/* CombatClashModal과 동일한 헤더 */}
        <div className="px-5 py-3 bg-gradient-to-r from-purple-950/85 via-stone-950 to-sky-950/80 border-b border-amber-800/50 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Swords className="w-4 h-4 text-amber-300" />
            <span className="font-bold text-sm font-fantasy text-amber-100">
              전투 주사위 대결 · 방어
            </span>
          </div>
          <span className="px-2 py-0.5 rounded-full bg-purple-950/90 border border-purple-500/60 text-[10px] font-bold text-purple-200 flex items-center gap-1">
            <Crown className="w-3 h-3 text-amber-300" /> 적군 공격
          </span>
        </div>

        {/* 공격자(몬스터) VS 방어자(내 영웅) — CombatClashModal 동일 2단 구조 */}
        <div className="p-4 sm:p-5 grid sm:grid-cols-[1fr_auto_1fr] gap-3.5 items-center">
          {/* 좌측: 공격자(몬스터) */}
          <div className="rounded-xl rpg-card p-3.5 space-y-2.5 text-center border-rose-500/40">
            <div className="flex items-center justify-center gap-2">
              {attackerIsMauler ? (
                <img
                  src="/assets/monsters/ettin_mauler.jpg"
                  alt={attackerName}
                  className="w-10 h-10 rounded-full object-cover border-2 border-amber-400 shrink-0"
                />
              ) : (
                <div className="w-10 h-10 rounded-full bg-purple-950 border-2 border-rose-400/70 flex items-center justify-center shrink-0">
                  <Skull className="w-5 h-5 text-amber-300" />
                </div>
              )}
              <div className="text-left min-w-0">
                <div className="text-[10px] text-rose-300 font-bold uppercase">공격자</div>
                <div className="text-sm font-bold font-fantasy text-amber-50 truncate">
                  {attackerName}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap justify-center gap-1.5 pt-1">
              {incoming.dice.map((d, i) => (
                <div
                  key={`${d.die}-${i}`}
                  className={`px-2.5 py-1.5 rounded-xl border-2 text-xs font-extrabold shadow ${
                    DIE_COLOR_STYLE[d.die] || "bg-stone-700 border-stone-400 text-white"
                  }`}
                >
                  <div className="text-[9px] opacity-80">{DIE_NAME_KO[d.die] || d.die}</div>
                  <div>{d.label}</div>
                </div>
              ))}
            </div>

            <div className="text-[11px] text-stone-300 pt-1 border-t border-amber-900/30">
              {incoming.miss ? (
                <span className="text-rose-400 font-bold">X 빗나감</span>
              ) : (
                <>
                  피해 <b className="text-rose-300">♥{incoming.dmg}</b> · 사거리{" "}
                  <b>{incoming.rng}</b>
                  {incoming.surge > 0 && (
                    <>
                      {" "}
                      · <b className="text-amber-300">⚡{incoming.surge}</b>
                    </>
                  )}
                </>
              )}
            </div>
          </div>

          {/* 중앙: VS 메달리온 */}
          <div className="flex flex-col items-center justify-center">
            <div className="w-10 h-10 rounded-full bg-stone-950 border border-amber-500/60 flex items-center justify-center font-fantasy font-extrabold text-amber-300 text-xs shadow-lg">
              VS
            </div>
          </div>

          {/* 우측: 방어자(내 영웅) */}
          <div className="rounded-xl rpg-card p-3.5 space-y-2.5 text-center border-sky-500/45">
            <div className="flex items-center justify-center gap-2">
              <HeroPortrait heroId={hero.id} className="w-10 h-10 shrink-0" />
              <div className="text-left min-w-0">
                <div className="text-[10px] text-sky-300 font-bold flex items-center gap-1">
                  <Shield className="w-3 h-3" /> 방어자 (나)
                </div>
                <div className="text-sm font-bold font-fantasy text-amber-50 truncate">
                  {heroNameKo(catalog, hero)}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap justify-center gap-1.5 pt-1 min-h-[46px] items-center">
              {rolling ? (
                <div className="flex items-center gap-2 text-xs text-sky-200 font-semibold animate-pulse">
                  <Dices className="w-5 h-5 text-amber-300 animate-spin" />
                  방어 주사위 굴리는 중...
                </div>
              ) : activeDefenseList.length > 0 ? (
                activeDefenseList.map((d, idx) => (
                  <div
                    key={`my-def-${d.die}-${idx}`}
                    className={`px-2.5 py-1.5 rounded-xl border-2 text-xs font-extrabold shadow ${
                      DIE_COLOR_STYLE[d.die] || "bg-stone-700 border-stone-400 text-white"
                    }`}
                  >
                    <div className="text-[9px] opacity-80">{DIE_NAME_KO[d.die] || d.die}</div>
                    <div>{isResultStage || manualOpen ? d.label : "대기"}</div>
                  </div>
                ))
              ) : (
                <span className="text-xs text-stone-400">방어 주사위 없음</span>
              )}
            </div>

            <div className="text-[11px] text-stone-300 pt-1 border-t border-amber-900/30">
              {rolling ? (
                <span className="text-stone-400">결과 집계 중...</span>
              ) : isResultStage || manualOpen ? (
                <>
                  방어 <b className="text-sky-300">🛡{totalShield}</b>
                </>
              ) : (
                <span className="text-amber-200/80">아래에서 방어 방식 선택</span>
              )}
            </div>
          </div>
        </div>

        {/* 수동 입력 눈 선택 영역 */}
        {!isResultStage && manualOpen && defenseDiceColors.length > 0 && (
          <div className="px-4 sm:px-5 pb-3 space-y-2">
            {defenseDiceColors.map((color, idx) => {
              const faces = catalog.dice[color]?.faces || [];
              const picked = defenseFaces[idx] || 1;
              return (
                <div key={`pick-${color}-${idx}`} className="space-y-1">
                  <div className="text-[11px] text-amber-200/85 font-semibold">
                    {catalog.dice[color]?.name_ko || `${DIE_NAME_KO[color] || color} 방어 주사위`} 눈
                    선택
                  </div>
                  <div className="grid grid-cols-3 gap-1">
                    {faces.map((f) => (
                      <button
                        key={f.face}
                        type="button"
                        onClick={() => setDefenseFaces((prev) => ({ ...prev, [idx]: f.face }))}
                        className={`py-1.5 px-1.5 rounded-lg text-xs border transition ${
                          picked === f.face
                            ? "bg-gradient-to-b from-sky-700 to-sky-950 border-sky-300 text-white font-bold shadow"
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
        )}

        {/* 하단 판정 배너 + 버튼 */}
        <div className="px-4 sm:px-5 pb-5 space-y-3">
          {isResultStage ? (
            <>
              <div
                className={`rounded-xl border px-4 py-3 text-center transition ${
                  incoming.miss
                    ? "bg-stone-950/90 border-emerald-600/70 text-emerald-300"
                    : finalDamage === 0
                      ? "bg-sky-950/65 border-sky-400/70 text-sky-100"
                      : "bg-gradient-to-r from-rose-950/85 via-amber-950/75 to-rose-950/85 border-rose-400/70 text-amber-100"
                }`}
              >
                {incoming.miss ? (
                  <div className="text-base font-extrabold font-fantasy">
                    적의 공격이 빗나갔습니다! (X 눈)
                  </div>
                ) : finalDamage === 0 ? (
                  <div className="text-base font-extrabold font-fantasy flex items-center justify-center gap-1.5">
                    <Shield className="w-4 h-4 text-sky-300" />
                    완전 방어! (♥{incoming.dmg} − 🛡{totalShield} = 피해 0)
                  </div>
                ) : (
                  <div className="space-y-0.5">
                    <div className="text-lg font-extrabold font-fantasy flex items-center justify-center gap-1.5">
                      <Sparkles className="w-4 h-4 text-amber-300" />
                      {heroNameKo(catalog, hero)} 피해 {finalDamage}!
                    </div>
                    <div className="text-[11px] text-amber-200/80 font-mono">
                      적 공격 ♥{incoming.dmg} − 내 방어 🛡{totalShield} = 최종 피해 {finalDamage}
                    </div>
                  </div>
                )}
              </div>

              <button
                type="button"
                disabled={busy}
                onClick={handleConfirmClose}
                className="w-full py-2.5 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-300/60 disabled:opacity-40 text-xs sm:text-sm font-bold text-amber-50 font-fantasy shadow"
              >
                확인
              </button>
            </>
          ) : (
            <>
              <div className="rounded-xl border border-amber-500/45 bg-stone-950/90 px-4 py-2.5 text-center text-xs">
                {rolling ? (
                  <span className="text-sky-200 font-semibold">방어 주사위가 멈추는 중...</span>
                ) : manualOpen ? (
                  <span className="text-amber-100 font-bold font-fantasy">
                    예상 결과: 공격 ♥{incoming.dmg} − 방어 🛡{totalShield} ={" "}
                    <span className="text-rose-300">최종 피해 {finalDamage}</span>
                  </span>
                ) : (
                  <span className="text-amber-200/90">
                    실물 방어 주사위를 굴려 <b>수동 입력</b>하거나 <b>랜덤으로 하기</b>를 누르세요.
                  </span>
                )}
              </div>

              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  disabled={busy || rolling}
                  onClick={handleRandomRoll}
                  className="py-2.5 px-3 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-300/60 disabled:opacity-40 text-xs sm:text-sm font-bold text-amber-50 flex items-center justify-center gap-1.5 font-fantasy shadow"
                >
                  <Dices className="w-4 h-4" /> 랜덤으로 하기
                </button>
                {manualOpen ? (
                  <button
                    type="button"
                    disabled={busy || rolling}
                    onClick={handleManualLock}
                    className="py-2.5 px-3 rounded-xl bg-gradient-to-b from-sky-700 to-sky-950 hover:from-sky-600 hover:to-sky-900 border border-sky-300/60 disabled:opacity-40 text-xs sm:text-sm font-bold text-white flex items-center justify-center gap-1.5 font-fantasy shadow"
                  >
                    <Shield className="w-4 h-4" /> 방어 확정
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={busy || rolling}
                    onClick={() => setManualOpen(true)}
                    className="py-2.5 px-3 rounded-xl bg-stone-900 hover:bg-stone-800 border border-sky-500/55 disabled:opacity-40 text-xs sm:text-sm font-bold text-sky-200 flex items-center justify-center gap-1.5 font-fantasy transition"
                  >
                    <Shield className="w-4 h-4" /> 수동 입력
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
