import React, { useEffect, useState } from "react";
import { Crown, Dices, Shield, Skull, Sparkles, Swords, X } from "lucide-react";
import { heroNameKo, monsterNameKo } from "../lib/gameHelpers";
import type { DiceFace, GameState, StaticCatalog } from "../lib/types";
import { HeroPortrait } from "./HeroPortrait";

export interface RolledDieDisplay {
  die: string;
  face: number;
  label: string;
  miss?: boolean;
  damage?: number;
  range?: number;
  surge?: number;
  shield?: number;
}

export interface CombatClashData {
  attackerId: string;
  attackerName: string;
  weaponName: string;
  targetId: string;
  targetName: string;
  targetIsMauler: boolean;
  attackDice: RolledDieDisplay[];
  defenseDice: RolledDieDisplay[];
  miss: boolean;
  totalDamage: number;
  totalRange: number;
  totalSurge: number;
  totalShield: number;
  finalDamage: number;
  aiRolledDefense: boolean;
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

function formatFace(f?: DiceFace): string {
  if (!f) return "?";
  if (f.miss) return "X 빗나감";
  const parts: string[] = [];
  if (f.range) parts.push(`사${f.range}`);
  if (f.damage) parts.push(`♥${f.damage}`);
  if (f.surge) parts.push(`⚡${f.surge}`);
  if (f.shield) parts.push(`🛡${f.shield}`);
  return parts.length ? parts.join(" ") : "빈눈";
}

function inferMonsterMetaFromId(targetId: string): { name: string; isMauler: boolean } {
  const lower = targetId.toLowerCase();
  if (lower.includes("ettin") || lower.includes("mauler")) {
    return { name: "에틴 마울러", isMauler: true };
  }
  if (lower.includes("goblin")) {
    return { name: "고블린 궁수", isMauler: false };
  }
  if (lower.includes("spider")) {
    return { name: "동굴 거미", isMauler: false };
  }
  return { name: targetId, isMauler: false };
}

export function buildCombatClashFromAction(
  catalog: StaticCatalog,
  state: GameState,
  action: Record<string, unknown>,
  aiRolledDefense = true,
  prevState?: GameState | null
): CombatClashData | null {
  if (action.type !== "attack") return null;
  const actorId = String(action.actor || "");
  const targetId = String(action.target || "");
  const hero = state.heroes[actorId] || prevState?.heroes[actorId];
  if (!hero) return null;

  // 일격에 처치된 몬스터(예: HP 2 고블린 궁수)는 공격 후 state.monsters에서 이미 삭제되므로 prevState → ID 추론 순으로 조회
  const monster = state.monsters[targetId] || prevState?.monsters[targetId] || null;
  const fallbackMeta = inferMonsterMetaFromId(targetId);

  const weaponId = String(action.weapon || "");
  const cls = catalog.classes.find((c) => c.id === hero.class_id);
  const weapon =
    cls?.starting_equipment.find((e) => e.id === weaponId) ||
    cls?.starting_equipment.find(
      (e) =>
        Boolean(e.id) &&
        hero.equipment.includes(e.id!) &&
        (e.attack_type === "melee" || e.attack_type === "ranged")
    );

  const rawAtk = Array.isArray(action.dice)
    ? (action.dice as Array<{ die: string; face: number }>)
    : [];
  const rawDef = Array.isArray(action.defense)
    ? (action.defense as Array<{ die: string; face: number }>)
    : [];

  let miss = false;
  let totalDamage = 0;
  let totalRange = 0;
  let totalSurge = 0;
  let totalShield = 0;

  const attackDice: RolledDieDisplay[] = rawAtk.map(({ die, face }) => {
    const f = catalog.dice[die]?.faces.find((x) => x.face === face);
    if (f?.miss) miss = true;
    totalDamage += f?.damage || 0;
    totalRange += f?.range || 0;
    totalSurge += f?.surge || 0;
    return {
      die,
      face,
      label: formatFace(f),
      miss: f?.miss,
      damage: f?.damage,
      range: f?.range,
      surge: f?.surge,
    };
  });

  const defenseDice: RolledDieDisplay[] = rawDef.map(({ die, face }) => {
    const f = catalog.dice[die]?.faces.find((x) => x.face === face);
    totalShield += f?.shield || 0;
    return {
      die,
      face,
      label: formatFace(f),
      shield: f?.shield,
    };
  });

  const finalDamage = miss ? 0 : Math.max(0, totalDamage - totalShield);

  return {
    attackerId: hero.id,
    attackerName: heroNameKo(catalog, hero),
    weaponName: weapon?.name_ko || "기본 무기",
    targetId,
    targetName: monster ? monsterNameKo(monster) : fallbackMeta.name,
    targetIsMauler: monster ? monster.is_mauler : fallbackMeta.isMauler,
    attackDice,
    defenseDice,
    miss,
    totalDamage,
    totalRange,
    totalSurge,
    totalShield,
    finalDamage,
    aiRolledDefense,
  };
}

interface CombatClashModalProps {
  clash: CombatClashData;
  onClose: () => void;
}

export const CombatClashModal: React.FC<CombatClashModalProps> = ({ clash, onClose }) => {
  const [rolling, setRolling] = useState(clash.aiRolledDefense && clash.defenseDice.length > 0);

  useEffect(() => {
    if (!clash.aiRolledDefense || clash.defenseDice.length === 0) {
      setRolling(false);
      return;
    }
    setRolling(true);
    const timer = window.setTimeout(() => setRolling(false), 750);
    return () => window.clearTimeout(timer);
  }, [clash]);

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="rpg-panel border border-amber-500/65 rounded-2xl max-w-xl w-full overflow-hidden shadow-[0_24px_64px_rgba(0,0,0,0.9)]">
        {/* 헤더 */}
        <div className="px-5 py-3 bg-gradient-to-r from-rose-950/80 via-stone-950 to-purple-950/80 border-b border-amber-800/50 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Swords className="w-4 h-4 text-amber-300" />
            <span className="font-bold text-sm font-fantasy text-amber-100">
              전투 주사위 대결
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-lg hover:bg-stone-800 text-stone-400 hover:text-amber-100"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* 공격 vs 방어 */}
        <div className="p-5 grid sm:grid-cols-[1fr_auto_1fr] gap-4 items-center">
          {/* 영웅 공격 */}
          <div className="rounded-xl rpg-card p-3.5 space-y-2.5 text-center border-rose-500/40">
            <div className="flex items-center justify-center gap-2">
              <HeroPortrait heroId={clash.attackerId} className="w-10 h-10 shrink-0" />
              <div className="text-left min-w-0">
                <div className="text-[10px] text-rose-300 font-bold uppercase">공격자</div>
                <div className="text-sm font-bold font-fantasy text-amber-50 truncate">
                  {clash.attackerName}
                </div>
                <div className="text-[10px] text-stone-400 truncate">{clash.weaponName}</div>
              </div>
            </div>

            <div className="flex flex-wrap justify-center gap-1.5 pt-1">
              {clash.attackDice.map((d, i) => (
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
              {clash.miss ? (
                <span className="text-rose-400 font-bold">X 빗나감</span>
              ) : (
                <>
                  피해 <b className="text-rose-300">♥{clash.totalDamage}</b> · 사거리{" "}
                  <b>{clash.totalRange}</b>
                  {clash.totalSurge > 0 && (
                    <>
                      {" "}
                      · <b className="text-amber-300">⚡{clash.totalSurge}</b>
                    </>
                  )}
                </>
              )}
            </div>
          </div>

          {/* VS */}
          <div className="flex flex-col items-center justify-center gap-1">
            <div className="w-10 h-10 rounded-full bg-stone-950 border border-amber-500/60 flex items-center justify-center font-fantasy font-extrabold text-amber-300 text-xs shadow-lg">
              VS
            </div>
          </div>

          {/* AI 어둠의 군주 방어 */}
          <div className="rounded-xl rpg-card p-3.5 space-y-2.5 text-center border-purple-500/45">
            <div className="flex items-center justify-center gap-2">
              {clash.targetIsMauler ? (
                <img
                  src="/assets/monsters/ettin_mauler.jpg"
                  alt={clash.targetName}
                  className="w-10 h-10 rounded-full object-cover border-2 border-amber-400 shrink-0"
                />
              ) : (
                <div className="w-10 h-10 rounded-full bg-purple-950 border-2 border-purple-400/70 flex items-center justify-center shrink-0">
                  <Skull className="w-5 h-5 text-amber-300" />
                </div>
              )}
              <div className="text-left min-w-0">
                <div className="text-[10px] text-purple-300 font-bold flex items-center gap-1">
                  <Crown className="w-3 h-3 text-amber-300" />
                  {clash.aiRolledDefense ? "AI 방어 굴림" : "방어자"}
                </div>
                <div className="text-sm font-bold font-fantasy text-amber-50 truncate">
                  {clash.targetName}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap justify-center gap-1.5 pt-1 min-h-[46px] items-center">
              {rolling ? (
                <div className="flex items-center gap-2 text-xs text-purple-200 font-semibold animate-pulse">
                  <Dices className="w-5 h-5 text-amber-300 animate-spin" />
                  AI 군주가 방어 주사위를 굴리는 중...
                </div>
              ) : clash.defenseDice.length > 0 ? (
                clash.defenseDice.map((d, i) => (
                  <div
                    key={`${d.die}-${i}`}
                    className={`px-2.5 py-1.5 rounded-xl border-2 text-xs font-extrabold shadow ${
                      DIE_COLOR_STYLE[d.die] || "bg-stone-700 border-stone-400 text-white"
                    }`}
                  >
                    <div className="text-[9px] opacity-80">{DIE_NAME_KO[d.die] || d.die}</div>
                    <div>{d.label}</div>
                  </div>
                ))
              ) : (
                <span className="text-xs text-stone-400">방어 주사위 없음</span>
              )}
            </div>

            <div className="text-[11px] text-stone-300 pt-1 border-t border-amber-900/30">
              {rolling ? (
                <span className="text-stone-400">결과 집계 중...</span>
              ) : (
                <>
                  방어 <b className="text-sky-300">🛡{clash.totalShield}</b>
                </>
              )}
            </div>
          </div>
        </div>

        {/* 최종 판정 배너 */}
        <div className="px-5 pb-5 space-y-3">
          <div
            className={`rounded-xl border px-4 py-3 text-center transition ${
              rolling
                ? "bg-stone-950/90 border-stone-700 text-stone-400"
                : clash.miss
                  ? "bg-stone-950/90 border-rose-700/70 text-rose-300"
                  : clash.finalDamage === 0
                    ? "bg-purple-950/60 border-purple-500/60 text-purple-200"
                    : "bg-gradient-to-r from-amber-950/80 via-rose-950/75 to-amber-950/80 border-amber-400/70 text-amber-100"
            }`}
          >
            {rolling ? (
              <div className="text-xs font-semibold">방어 주사위가 멈추는 중...</div>
            ) : clash.miss ? (
              <div className="text-base font-extrabold font-fantasy">
                공격이 빗나갔습니다! (X 눈)
              </div>
            ) : clash.finalDamage === 0 ? (
              <div className="text-base font-extrabold font-fantasy flex items-center justify-center gap-1.5">
                <Shield className="w-4 h-4 text-sky-300" />
                완전 방어! (♥{clash.totalDamage} − 🛡{clash.totalShield} = 피해 0)
              </div>
            ) : (
              <div className="space-y-0.5">
                <div className="text-lg font-extrabold font-fantasy flex items-center justify-center gap-1.5">
                  <Sparkles className="w-4 h-4 text-amber-300" />
                  명중! {clash.targetName}에게 피해 {clash.finalDamage}!
                </div>
                <div className="text-[11px] text-amber-200/80 font-mono">
                  공격 ♥{clash.totalDamage} − AI 방어 🛡{clash.totalShield} = 최종 피해{" "}
                  {clash.finalDamage}
                </div>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={onClose}
            className="w-full py-2.5 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-300/60 text-xs font-bold text-amber-50 font-fantasy shadow"
          >
            확인
          </button>
        </div>
      </div>
    </div>
  );
};
