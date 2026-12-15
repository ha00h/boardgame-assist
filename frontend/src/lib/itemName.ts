export const ITEM_KO: Record<string,string> = {
  molotov: "화염병",
  health_potion: "생명력 포션",
  stamina_potion: "체력 포션",
  nothing: "아무것도 없음",
  warding_talisman: "액막이 부적",
  treasure_chest: "보물상자",
  curse_doll: "저주인형",
  power_potion: "파워 포션",
  lucky_charm_shop: "행운의 부적",
  mana_channeling: "마나 운용",
  ring_of_might: "힘의 반지",
  scorpion_helm: "전갈 투구",
  heavy_cloak: "무거운 망토",
  chain_mail: "사슬갑옷",
  leather_armor: "가죽 갑옷",
  iron_shield: "철제 방패",
  magic_staff: "마법 지팡이",
  sunbeam: "태양 광선",
  sacrifice: "제물",
  sling: "투석구",
  crossbow: "석궁",
  elm_longbow: "느릅나무 대궁",
  hammer_of_light: "빛의 해머",
  iron_spear: "철제 창",
  steel_broadsword: "강철 브로드소드",
  iron_battleaxe: "철제 전투도끼",
};
/** 아이템 이름 해석 공용 함수.
 * 수색·상점 카드는 문자열 ID 또는 객체로 올 수 있어 한 곳에서 처리한다.
 */
export function itemIdOf(raw: unknown): string {
  if (typeof raw === "string") return raw.split("#")[0];
  const obj = raw as { id?: unknown; card_id?: unknown } | null;
  return String(obj?.id ?? obj?.card_id ?? raw ?? "").split("#")[0];
}

export function itemNameKo(raw: unknown, nameMap?: Record<string, string>): string {
  const base = itemIdOf(raw);
  return nameMap?.[base] || ITEM_KO[base] || base.replace(/_/g, " ");
}
