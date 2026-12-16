import React, { useState } from "react";
import { Backpack, CheckCircle2, Heart, Skull, Sparkles, Swords, Trophy, X, Zap } from "lucide-react";
import { getPartyName, heroNameKo } from "../lib/gameHelpers";
import { ITEM_KO } from "../lib/itemName";
import type { GameState, HeroState, StaticCatalog } from "../lib/types";
import { HeroPortrait } from "./HeroPortrait";

interface PlayerGameOverModalProps {
  catalog: StaticCatalog;
  state: GameState;
  hero: HeroState;
  sessionId?: number;
  partyName?: string;
  framed?: boolean;
  onDismiss: () => void;
}

const FALLBACK_ITEM_KO: Record<string, string> = {
  wooden_shield: "나무 방패",
  chipped_greataxe: "금간 거대도끼",
  iron_longsword: "철제 장검",
  throwing_dagger: "투척용 단검",
  lucky_charm: "행운의 부적",
  yew_shortbow: "주목나무 단궁",
  iron_mace: "철제 메이스",
  oak_staff: "오크나무 지팡이",
  reapers_scythe: "사신의 낫",
  arcane_bolt: "신비한 화살",
  health_potion: "치유 물약",
  stamina_potion: "기력 물약",
  power_potion: "힘의 물약",
  fire_flask: "화염 플라스크",
  warding_talisman: "수호의 부적",
  treasure_chest: "보물 상자",
};

function itemLabelKo(catalog: StaticCatalog, raw: unknown): string {
  const id =
    typeof raw === "string"
      ? raw
      : String((raw as { card?: string; id?: string })?.card ?? (raw as { id?: string })?.id ?? "");
  const base = id.split("#")[0];
  if (ITEM_KO[base]) return ITEM_KO[base];
  if (FALLBACK_ITEM_KO[base]) return FALLBACK_ITEM_KO[base];
  for (const cls of catalog.classes) {
    for (const eq of cls.starting_equipment) {
      if (eq.id === base && eq.name_ko) return eq.name_ko;
    }
  }
  return base.replace(/_/g, " ");
}

/**
 * 플레이어 개인 폰/태블릿 전용 승/패 종료 화면:
 * - 공용 보드의 전체 캠페인 결산서(GameOverModal)와 역할을 분리
 * - 내 영웅의 승패·최종 상태·획득 경험치·전리품만 깔끔하게 보여주고 '닫기'로 세션 종료
 */
export const PlayerGameOverModal: React.FC<PlayerGameOverModalProps> = ({
  catalog,
  state,
  hero,
  sessionId,
  partyName,
  framed = false,
  onDismiss,
}) => {
  const [closedNotice, setClosedNotice] = useState(false);
  const heroesWon = state.winner === "heroes";
  const resolvedPartyName = partyName?.trim() || getPartyName(sessionId);
  const hpLeft = Math.max(0, hero.max_health - hero.damage);
  const hpPct = Math.max(0, (hpLeft / hero.max_health) * 100);
  const fatPct = Math.min(100, (hero.fatigue / Math.max(1, hero.stamina)) * 100);

  const equips = (hero.equipment || []).map((id) => itemLabelKo(catalog, id));
  const loot = [...(hero.search_cards || []), ...(hero.shop_cards || [])].map((raw) =>
    itemLabelKo(catalog, raw)
  );

  const handleClosePage = () => {
    // QR/새 창으로 열린 플레이어 탭은 window.close()로 닫힘; 브라우저 정책상 차단되면 종료 안내 화면 표시
    if (!framed) {
      window.close();
    }
    setClosedNotice(true);
  };

  const overlayPosClass = framed ? "absolute inset-0 z-50" : "fixed inset-0 z-50";

  if (closedNotice) {
    return (
      <div
        className={`${overlayPosClass} bg-stone-950/95 backdrop-blur-sm flex items-center justify-center p-5`}
      >
        <div className="rpg-panel border border-amber-500/50 rounded-2xl max-w-xs w-full p-6 text-center space-y-4 shadow-2xl">
          <div className="w-12 h-12 mx-auto rounded-full bg-emerald-950/80 border border-emerald-500/60 flex items-center justify-center">
            <CheckCircle2 className="w-6 h-6 text-emerald-300" />
          </div>
          <div className="space-y-1">
            <h3 className="text-base font-extrabold font-fantasy text-amber-50">
              모험이 종료되었습니다
            </h3>
            <p className="text-xs text-stone-400 leading-relaxed">
              수고하셨습니다! 이제 이 브라우저 탭을 닫으셔도 됩니다.
            </p>
          </div>
          {framed && (
            <button
              type="button"
              onClick={() => {
                setClosedNotice(false);
                onDismiss();
              }}
              className="w-full py-2 rounded-xl bg-stone-900 hover:bg-stone-800 border border-amber-800/60 text-xs font-bold text-amber-200"
            >
              미리보기로 돌아가기
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div
      className={`${overlayPosClass} bg-black/85 backdrop-blur-sm flex items-center justify-center p-4`}
    >
      <div className="rpg-panel border border-amber-500/60 rounded-2xl max-w-sm w-full overflow-hidden shadow-[0_24px_64px_rgba(0,0,0,0.9)]">
        {/* 상단 승/패 비주얼 헤더 */}
        <div
          className={`px-5 pt-6 pb-4 text-center space-y-2.5 border-b border-amber-900/45 ${
            heroesWon
              ? "bg-gradient-to-b from-amber-950/75 via-emerald-950/35 to-transparent"
              : "bg-gradient-to-b from-purple-950/85 via-rose-950/35 to-transparent"
          }`}
        >
          <div
            className={`w-16 h-16 mx-auto rounded-full flex items-center justify-center border-2 shadow-xl ${
              heroesWon
                ? "bg-gradient-to-b from-amber-500/35 to-emerald-950 border-amber-300 text-amber-200"
                : "bg-gradient-to-b from-purple-700/40 to-stone-950 border-rose-400/80 text-rose-200"
            }`}
          >
            {heroesWon ? <Trophy className="w-8 h-8" /> : <Skull className="w-8 h-8" />}
          </div>
          <div className="space-y-1">
            <div className="text-[10px] font-bold tracking-[0.2em] uppercase text-amber-300/80 font-fantasy">
              제 {state.round} 라운드 · 전투 종료
            </div>
            <h2
              className={`text-2xl font-extrabold font-fantasy ${
                heroesWon ? "text-amber-100" : "text-rose-200"
              }`}
            >
              {heroesWon ? `${resolvedPartyName} 승리!` : "어둠의 군주 승리"}
            </h2>
            <p className="text-xs text-stone-300 leading-relaxed">
              {heroesWon
                ? "에틴 마울러를 물리치고 아린으로 향하는 길을 지켜냈습니다!"
                : "어둠의 군세가 숲을 장악했습니다. 다음 여정에서 설욕하세요."}
            </p>
          </div>
        </div>

        {/* 내 영웅 최종 결과 카드 */}
        <div className="p-4 space-y-3">
          <div className="rounded-xl rpg-card p-3 space-y-2.5">
            <div className="flex items-center gap-2.5">
              <HeroPortrait
                heroId={hero.id}
                className={`w-11 h-11 shrink-0 ${hero.knocked_out ? "grayscale opacity-65" : ""}`}
              />
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-1">
                  <span className="font-bold text-sm text-amber-50 font-fantasy truncate">
                    {heroNameKo(catalog, hero)}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-emerald-950/90 border border-emerald-500/60 text-[10px] font-bold text-emerald-200 flex items-center gap-0.5 shrink-0">
                    <Sparkles className="w-2.5 h-2.5" /> +1 XP
                  </span>
                </div>
                <div className="text-[11px] text-stone-400 mt-0.5">
                  최종 상태: {hero.knocked_out ? "쓰러짐" : "생존"} · 탈출 게이지{" "}
                  {state.overlord_fatigue_tokens}/5
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 text-[11px] font-mono">
              <div className="space-y-1">
                <div className="flex items-center justify-between text-rose-300">
                  <span className="flex items-center gap-1 font-sans">
                    <Heart className="w-3 h-3" /> 체력
                  </span>
                  <span>
                    {hpLeft}/{hero.max_health}
                  </span>
                </div>
                <div className="h-1.5 rounded-full bg-stone-950 overflow-hidden">
                  <div className="h-full bg-rose-500" style={{ width: `${hpPct}%` }} />
                </div>
              </div>
              <div className="space-y-1">
                <div className="flex items-center justify-between text-amber-300">
                  <span className="flex items-center gap-1 font-sans">
                    <Zap className="w-3 h-3" /> 피로
                  </span>
                  <span>
                    {hero.fatigue}/{hero.stamina}
                  </span>
                </div>
                <div className="h-1.5 rounded-full bg-stone-950 overflow-hidden">
                  <div className="h-full bg-amber-400" style={{ width: `${fatPct}%` }} />
                </div>
              </div>
            </div>

            {(equips.length > 0 || loot.length > 0) && (
              <div className="flex flex-wrap gap-1 pt-2 border-t border-amber-900/35">
                {equips.map((name, i) => (
                  <span
                    key={`eq-${i}`}
                    className="px-2 py-0.5 rounded bg-stone-950 border border-stone-700 text-[10px] text-stone-200 flex items-center gap-1"
                  >
                    <Swords className="w-2.5 h-2.5 text-amber-400" /> {name}
                  </span>
                ))}
                {loot.map((name, i) => (
                  <span
                    key={`loot-${i}`}
                    className="px-2 py-0.5 rounded bg-amber-950/85 border border-amber-500/60 text-[10px] font-semibold text-amber-200 flex items-center gap-1"
                  >
                    <Backpack className="w-2.5 h-2.5 text-amber-300" /> {name}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="text-[11px] text-center text-stone-400">
            전체 원정대 보상과 플레이 일지는 공용 화면에서 확인할 수 있습니다.
          </div>

          {/* 하단 버튼: 전장 보기 / 닫기 */}
          <div className="grid grid-cols-[1fr_1.4fr] gap-2 pt-1">
            <button
              type="button"
              onClick={onDismiss}
              className="py-2.5 px-3 rounded-xl bg-stone-900 hover:bg-stone-800 border border-amber-900/50 text-xs font-semibold text-stone-300 hover:text-amber-100 transition"
            >
              전장 보기
            </button>
            <button
              type="button"
              onClick={handleClosePage}
              className="py-2.5 px-3 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-300/60 text-xs sm:text-sm font-bold text-amber-50 flex items-center justify-center gap-1.5 font-fantasy shadow-lg transition"
            >
              <X className="w-4 h-4" /> 닫기
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
