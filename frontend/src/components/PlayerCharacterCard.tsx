import React, { useMemo, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Backpack,
  BookOpen,
  Brain,
  Crown,
  Eye,
  Footprints,
  Heart,
  Shield,
  Sparkles,
  Swords,
  Zap,
} from "lucide-react";
import { conditionNameKo, heroNameKo } from "../lib/gameHelpers";
import { ITEM_KO } from "../lib/itemName";
import type { GameState, HeroState, StaticCatalog } from "../lib/types";
import { HeroPortrait } from "./HeroPortrait";

interface PlayerCharacterCardProps {
  catalog: StaticCatalog;
  state: GameState;
  hero: HeroState;
  isMyTurn: boolean;
  busy: boolean;
  onAction: (action: Record<string, unknown>) => Promise<void>;
}

const DEFENSE_DIE_KO: Record<string, string> = {
  gray: "회색",
  brown: "갈색",
  black: "검정",
};

const HERO_FEAT_KO: Record<string, string> = {
  grisban_the_thirsty: "분노의 일격 (추가 공격)",
  syndrael: "전장의 결의 (추가 이동·회복)",
  jain_fairwood: "신속한 도약 (이동·공격)",
  tomble_burrowell: "은밀한 기습",
  avric_albright: "성스러운 축복 (치유)",
  ashrian: "정령의 가호",
  widow_tarha: "암흑의 집중 (재굴림)",
  leoric_of_the_book: "고대 룬의 힘",
};

const EXTRA_ITEM_KO: Record<string, string> = {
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
  curse_doll: "저주 인형",
};

function resolveEquipMeta(catalog: StaticCatalog, itemId: string) {
  for (const cls of catalog.classes) {
    for (const eq of cls.starting_equipment) {
      if (eq.id === itemId) {
        return {
          name: eq.name_ko || EXTRA_ITEM_KO[itemId] || ITEM_KO[itemId] || itemId,
          hands: eq.hands,
          slotLabel: eq.hands_ko || eq.slot_ko || (eq.attack_type ? "무기" : "장비"),
        };
      }
    }
  }
  return {
    name: ITEM_KO[itemId] || EXTRA_ITEM_KO[itemId] || itemId.replace(/_/g, " "),
    hands: itemId === "wooden_shield" ? "one_handed" : undefined,
    slotLabel: itemId === "wooden_shield" ? "한손" : "장비",
  };
}

export const PlayerCharacterCard: React.FC<PlayerCharacterCardProps> = ({
  catalog,
  state,
  hero,
  isMyTurn,
  busy,
  onAction,
}) => {
  // 탭 바 없이 카드 내부 버튼으로 캐릭터 정보 ↔ 인벤토리 전환
  const [panel, setPanel] = useState<"sheet" | "inventory">("sheet");

  const staticHero = useMemo(
    () => catalog.heroes.find((h) => h.id === hero.id),
    [catalog.heroes, hero.id]
  );
  const staticClass = useMemo(
    () => catalog.classes.find((c) => c.id === hero.class_id),
    [catalog.classes, hero.class_id]
  );

  const hpLeft = Math.max(0, hero.max_health - hero.damage);
  const defenseLabel =
    (hero.defense || []).map((d) => DEFENSE_DIE_KO[d] || d).join(", ") || "없음";
  const attrs = staticHero?.attributes || {
    might: 3,
    knowledge: 3,
    willpower: 3,
    awareness: 3,
  };
  const featName =
    staticHero?.heroic_feat_ko || HERO_FEAT_KO[hero.id] || "영웅 위업";
  const featUsed = Boolean((hero as unknown as { heroic_feat_used?: boolean }).heroic_feat_used);
  const skillObj = staticClass?.starting_skills?.[0];
  const skillName = skillObj?.name_ko || `${staticClass?.name_ko || "직업"} 기본 기술`;
  const skillId = skillObj?.id || "";

  const equippedList = useMemo(
    () =>
      (hero.equipment || []).map((id) => ({
        id,
        ...resolveEquipMeta(catalog, id),
      })),
    [catalog, hero.equipment]
  );

  // 소지 중이지만 미착용인 장비(시작 장비 해제분 + 상점 카드)
  const bagEquipList = useMemo(() => {
    const equippedSet = new Set(hero.equipment || []);
    const allOwnedIds = new Set<string>();
    for (const eq of staticClass?.starting_equipment || []) {
      const id = eq.id || eq.ref;
      if (id) allOwnedIds.add(id);
    }
    for (const raw of hero.shop_cards || []) {
      const id = typeof raw === "string" ? raw : String((raw as { id?: string })?.id ?? "");
      if (id) allOwnedIds.add(id);
    }
    const unequipped: Array<{ id: string; name: string; hands?: string; slotLabel: string }> = [];
    for (const id of allOwnedIds) {
      if (!equippedSet.has(id)) {
        unequipped.push({ id, ...resolveEquipMeta(catalog, id) });
      }
    }
    return unequipped;
  }, [catalog, hero.equipment, hero.shop_cards, staticClass]);

  // 사용 가능한 수색 카드(소모품/아이템)
  const usableSearchList = useMemo(() => {
    return (hero.search_cards || []).map((raw: unknown) => {
      const obj = typeof raw === "object" && raw !== null ? (raw as Record<string, unknown>) : null;
      const id = typeof raw === "string" ? raw : String(obj?.id ?? obj?.card_id ?? "");
      const base = (obj?.card ? String(obj.card) : id.split("#")[0]) || id;
      const flipped = Boolean(obj?.flipped);
      const name = ITEM_KO[base] || EXTRA_ITEM_KO[base] || base.replace(/_/g, " ");
      return { id, base, flipped, name };
    });
  }, [hero.search_cards]);

  const totalInventoryCount = equippedList.length + bagEquipList.length + usableSearchList.length;
  const inventoryPreviewLabel =
    equippedList.length > 0
      ? totalInventoryCount > 1
        ? `${equippedList[0].name} 외 ${totalInventoryCount - 1}`
        : equippedList[0].name
      : `${totalInventoryCount}개 보유`;

  // 착용 시 손 슬롯(최대 2손) 충돌이 있으면 기존 장비 자동 교체, 여유 있으면 추가 착용
  const handleEquipItem = async (itemId: string, hands?: string) => {
    const needHands = hands === "two_handed" ? 2 : hands === "one_handed" ? 1 : 0;
    const unequip: string[] = [];
    if (needHands > 0) {
      let usedHands = 0;
      const handItems: Array<{ id: string; h: number }> = [];
      for (const eq of equippedList) {
        const h = eq.hands === "two_handed" ? 2 : eq.hands === "one_handed" ? 1 : 0;
        if (h > 0) {
          usedHands += h;
          handItems.push({ id: eq.id, h });
        }
      }
      if (usedHands + needHands > 2) {
        let freed = 0;
        for (const hi of handItems) {
          unequip.push(hi.id);
          freed += hi.h;
          if (usedHands - freed + needHands <= 2) break;
        }
      }
    }
    await onAction({
      type: "equip",
      hero: hero.id,
      item: itemId,
      ...(unequip.length > 0 ? { unequip } : {}),
    });
  };

  if (panel === "inventory") {
    return (
      <div className="rpg-panel rounded-2xl p-3 h-[248px] flex flex-col gap-2.5 border border-amber-600/50 overflow-hidden">
        {/* 인벤토리 헤더 (캐릭터 정보로 복귀) */}
        <div className="shrink-0 flex items-center justify-between gap-2 pb-1.5 border-b border-amber-900/45">
          <div className="flex items-center gap-1.5 text-xs font-bold text-amber-200 font-fantasy">
            <Backpack className="w-4 h-4 text-amber-400" />
            <span>인벤토리</span>
            <span className="text-[10px] text-stone-400 font-sans font-normal">
              (착용 {equippedList.length} · 소지 {bagEquipList.length + usableSearchList.length})
            </span>
          </div>
          <button
            type="button"
            onClick={() => setPanel("sheet")}
            className="px-2.5 py-1 rounded-lg bg-stone-900 hover:bg-stone-800 border border-amber-700/60 text-[11px] font-bold text-amber-200 flex items-center gap-1 transition"
          >
            <ArrowLeft className="w-3 h-3" /> 캐릭터 정보
          </button>
        </div>

        {/* 좌: 착용 아이템 / 우: 소지 아이템 */}
        <div className="flex-1 min-h-0 grid grid-cols-2 gap-2.5">
          {/* 왼쪽: 착용 아이템 */}
          <div className="rounded-xl bg-stone-950/75 border border-amber-900/40 p-2 flex flex-col gap-1.5 min-h-0">
            <div className="shrink-0 text-[11px] font-bold text-amber-300/90 flex items-center gap-1 font-fantasy">
              <Swords className="w-3 h-3" /> 착용 아이템
            </div>
            {equippedList.length > 0 ? (
              <div className="flex-1 min-h-0 space-y-1.5 overflow-y-auto pr-0.5">
                {equippedList.map((eq) => (
                  <div
                    key={eq.id}
                    className="rounded-lg rpg-card px-2 py-1.5 flex items-center justify-between gap-1 text-[11px]"
                  >
                    <div className="min-w-0">
                      <div className="font-bold text-amber-100 truncate">{eq.name}</div>
                      <div className="text-[9px] text-stone-400">{eq.slotLabel}</div>
                    </div>
                    {isMyTurn && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => onAction({ type: "unequip", hero: hero.id, item: eq.id })}
                        className="shrink-0 px-1.5 py-0.5 rounded bg-stone-900 hover:bg-stone-800 border border-stone-700 text-[10px] text-stone-300 hover:text-amber-100 disabled:opacity-40"
                      >
                        해제
                      </button>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-[11px] text-stone-500 py-3 text-center">착용 장비 없음</div>
            )}
          </div>

          {/* 오른쪽: 소지 아이템 (착용 가능 → 착용 / 사용 가능 → 사용) */}
          <div className="rounded-xl bg-stone-950/75 border border-amber-900/40 p-2 flex flex-col gap-1.5 min-h-0">
            <div className="shrink-0 text-[11px] font-bold text-emerald-300/90 flex items-center gap-1 font-fantasy">
              <Backpack className="w-3 h-3" /> 소지 아이템
            </div>
            {bagEquipList.length > 0 || usableSearchList.length > 0 ? (
              <div className="flex-1 min-h-0 space-y-1.5 overflow-y-auto pr-0.5">
                {bagEquipList.map((item) => (
                  <div
                    key={`bag-${item.id}`}
                    className="rounded-lg rpg-card px-2 py-1.5 flex items-center justify-between gap-1 text-[11px]"
                  >
                    <div className="min-w-0">
                      <div className="font-bold text-amber-100 truncate">{item.name}</div>
                      <div className="text-[9px] text-amber-300/70">{item.slotLabel} · 교체/추가</div>
                    </div>
                    <button
                      type="button"
                      disabled={busy || !isMyTurn}
                      onClick={() => handleEquipItem(item.id, item.hands)}
                      className="shrink-0 px-2 py-0.5 rounded bg-amber-700 hover:bg-amber-600 disabled:opacity-40 text-[10px] font-bold text-amber-50"
                    >
                      착용
                    </button>
                  </div>
                ))}

                {usableSearchList.map((item, idx) => (
                  <div
                    key={`use-${item.id}-${idx}`}
                    className={`rounded-lg rpg-card px-2 py-1.5 flex items-center justify-between gap-1 text-[11px] ${
                      item.flipped ? "opacity-55" : ""
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="font-bold text-emerald-100 truncate">{item.name}</div>
                      <div className="text-[9px] text-stone-400">
                        {item.flipped ? "사용 완료" : "수색 아이템"}
                      </div>
                    </div>
                    <button
                      type="button"
                      disabled={busy || !isMyTurn || item.flipped}
                      onClick={() =>
                        onAction({ type: "use_search_card", hero: hero.id, card: item.id })
                      }
                      className="shrink-0 px-2 py-0.5 rounded bg-emerald-700 hover:bg-emerald-600 disabled:opacity-40 text-[10px] font-bold text-emerald-50"
                    >
                      {item.flipped ? "완료" : "사용"}
                    </button>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-[11px] text-stone-500 py-3 text-center">
                수색으로 얻은 아이템이 표시됩니다
              </div>
            )}
          </div>
        </div>
      </div>
    );
  }

  // 기본 뷰: 인벤토리와 동일한 고정 높이(h-[248px]) 2단 게임 카드형 캐릭터 정보창
  return (
    <div className="rpg-panel rounded-2xl p-3 h-[248px] flex flex-col justify-between border border-amber-600/50 overflow-hidden">
      <div className="flex-1 min-h-0 grid grid-cols-[1.02fr_1fr] gap-2.5">
        {/* 왼쪽 컬럼: 초상화·이름·이동력·생명력·피로도·방어주사위·피로 이동 */}
        <div className="flex flex-col justify-between pr-2 border-r border-amber-900/40">
          <div className="flex items-center gap-2">
            <HeroPortrait heroId={hero.id} className="w-10 h-10 shrink-0" />
            <div className="min-w-0">
              <div className="font-bold text-xs sm:text-sm text-amber-50 font-fantasy truncate">
                {heroNameKo(catalog, hero)}
              </div>
              <div className="text-[11px] text-amber-200/90 flex items-center gap-1">
                <Footprints className="w-3 h-3 text-amber-400" />
                <span>이동력 {hero.speed}</span>
                {state.movement_points > 0 && isMyTurn && (
                  <span className="text-emerald-300 font-bold">(+{state.movement_points})</span>
                )}
              </div>
            </div>
          </div>

          {/* 핵심 수치 3줄 */}
          <div className="space-y-1.5 text-[11px]">
            <div className="flex items-center justify-between">
              <span className="text-rose-300 flex items-center gap-1 font-semibold">
                <Heart className="w-3 h-3" /> 생명력
              </span>
              <span className="font-mono font-bold text-amber-50">
                {hpLeft}/{hero.max_health}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-amber-300 flex items-center gap-1 font-semibold">
                <Zap className="w-3 h-3" /> 피로도
              </span>
              <span className="font-mono font-bold text-amber-50">
                {hero.fatigue}/{hero.stamina}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-sky-300 flex items-center gap-1 font-semibold">
                <Shield className="w-3 h-3" /> 방어 주사위
              </span>
              <span className="font-bold text-stone-200">({defenseLabel})</span>
            </div>
          </div>

          <button
            type="button"
            disabled={busy || !isMyTurn || hero.knocked_out || hero.fatigue >= hero.stamina}
            onClick={() => onAction({ type: "gain_movement", actor: hero.id, fatigue: 1 })}
            className="w-full py-2 px-2 rounded-xl bg-stone-900/95 hover:bg-stone-800 border border-amber-800/60 disabled:opacity-40 text-[11px] font-bold text-amber-200 transition"
          >
            +1 이동 (피로 ⚡1)
          </button>
        </div>

        {/* 오른쪽 컬럼: 4대 스탯 + 위업 버튼 + 스킬 버튼 + 인벤토리 보기 버튼 */}
        <div className="flex flex-col justify-between gap-1.5 min-w-0">
          {/* 4대 스탯 (2×2) */}
          <div className="grid grid-cols-2 gap-x-2 gap-y-0.5 text-[11px] bg-stone-950/75 border border-amber-900/35 rounded-lg px-2 py-1.5">
            <div className="flex items-center justify-between">
              <span className="text-stone-300 flex items-center gap-1">
                <Swords className="w-3 h-3 text-amber-400" /> 힘
              </span>
              <span className="font-mono font-extrabold text-amber-100">{attrs.might}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-stone-300 flex items-center gap-1">
                <BookOpen className="w-3 h-3 text-sky-400" /> 지력
              </span>
              <span className="font-mono font-extrabold text-amber-100">{attrs.knowledge}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-stone-300 flex items-center gap-1">
                <Brain className="w-3 h-3 text-purple-300" /> 정신력
              </span>
              <span className="font-mono font-extrabold text-amber-100">{attrs.willpower}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-stone-300 flex items-center gap-1">
                <Eye className="w-3 h-3 text-emerald-300" /> 탐지력
              </span>
              <span className="font-mono font-extrabold text-amber-100">{attrs.awareness}</span>
            </div>
          </div>

          {/* 위업 & 스킬 — 터치하기 편한 전용 액션 버튼 */}
          <div className="space-y-1.5">
            <button
              type="button"
              disabled={busy || !isMyTurn || featUsed || hero.knocked_out}
              onClick={() =>
                onAction({
                  type: "use_heroic_feat",
                  hero: hero.id,
                  dice: {
                    red: [
                      Math.floor(Math.random() * 6) + 1,
                      Math.floor(Math.random() * 6) + 1,
                    ],
                  },
                })
              }
              title={`영웅 위업: ${featName}`}
              className="w-full py-1.5 px-2 rounded-lg bg-gradient-to-r from-violet-950/90 to-stone-900 hover:from-violet-900 hover:to-stone-800 border border-violet-500/55 disabled:opacity-45 flex items-center justify-between gap-1.5 text-[11px] transition shadow-sm"
            >
              <span className="flex items-center gap-1 min-w-0">
                <Crown className="w-3.5 h-3.5 text-amber-300 shrink-0" />
                <span className="truncate font-bold text-amber-50">위업 · {featName}</span>
              </span>
              <span
                className={`shrink-0 px-1.5 py-0.5 rounded text-[9px] font-bold ${
                  featUsed
                    ? "bg-stone-800 text-stone-400"
                    : "bg-violet-700/90 text-amber-100"
                }`}
              >
                {featUsed ? "완료" : "사용"}
              </span>
            </button>

            <button
              type="button"
              disabled={busy || !isMyTurn || !skillId || hero.knocked_out}
              onClick={() =>
                onAction({
                  type: "use_skill",
                  hero: hero.id,
                  skill_id: skillId,
                })
              }
              title={`직업 스킬: ${skillName}`}
              className="w-full py-1.5 px-2 rounded-lg bg-gradient-to-r from-emerald-950/85 to-stone-900 hover:from-emerald-900/90 hover:to-stone-800 border border-emerald-500/45 disabled:opacity-45 flex items-center justify-between gap-1.5 text-[11px] transition shadow-sm"
            >
              <span className="flex items-center gap-1 min-w-0">
                <Sparkles className="w-3.5 h-3.5 text-emerald-300 shrink-0" />
                <span className="truncate font-bold text-emerald-50">스킬 · {skillName}</span>
              </span>
              <span className="shrink-0 px-1.5 py-0.5 rounded bg-emerald-800/90 text-emerald-100 text-[9px] font-bold">
                발동
              </span>
            </button>
          </div>

          {/* 인벤토리 보기 전환 버튼 */}
          <button
            type="button"
            onClick={() => setPanel("inventory")}
            className="w-full rounded-xl bg-gradient-to-b from-stone-800/95 to-stone-950 hover:from-amber-950/70 hover:to-stone-900 border border-amber-600/55 px-2.5 py-1.5 flex items-center justify-between gap-1.5 text-left transition shadow"
          >
            <div className="flex items-center gap-1.5 min-w-0">
              <Backpack className="w-4 h-4 text-amber-400 shrink-0" />
              <div className="min-w-0">
                <div className="text-[11px] font-bold text-amber-100 font-fantasy leading-tight">
                  인벤토리 보기
                </div>
                <div className="text-[9px] text-amber-300/75 truncate">
                  ({inventoryPreviewLabel})
                </div>
              </div>
            </div>
            <ArrowRight className="w-3.5 h-3.5 text-amber-300 shrink-0" />
          </button>
        </div>
      </div>

      {/* 상태이상이 있을 때만 컴팩트 배지 줄 표시 */}
      {hero.conditions.length > 0 && (
        <div className="shrink-0 flex flex-wrap gap-1 pt-1 border-t border-amber-900/35">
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
  );
};
