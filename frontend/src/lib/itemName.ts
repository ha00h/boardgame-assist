import type { StaticCatalog } from "./types";

/**
 * 게임 내 모든 아이템·수색 카드·상점 카드·어둠의 군주 카드의 단일 한글 사전.
 * 내부 ID(snake_case)는 데이터 조회 키로만 사용하고, UI에는 이 사전의 한글명만 표시한다.
 */
export const ITEM_KO: Record<string, string> = {
  // 시작 장비 (10종)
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

  // 수색 카드 (공식 8종)
  molotov: "화염병",
  potion_life: "생명력 포션",
  potion_vigor: "체력 포션",
  potion_power: "파워 포션",
  nothing: "아무것도 없다",
  ward_charm: "액막이 부적",
  treasure_chest: "보물 상자",
  curse_doll: "저주 인형",

  // 1막 상점 카드 (공식 18종)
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

  // 어둠의 군주 카드 (공식 10종)
  dash: "질주",
  frenzy: "광분",
  dark_fortune: "어두운 행운",
  dark_power: "어두운 힘",
  snare_trap: "올가미 함정",
  pit_trap: "구덩이 함정",
  poison_arrow: "독 화살",
  word_of_pain: "고통의 말",
  deadly_strike: "치명적인 타격",
  dark_charm: "어두운 매력",

  // 미리보기/구형 데이터 호환 별칭
  health_potion: "생명력 포션",
  stamina_potion: "체력 포션",
  power_potion: "파워 포션",
  fire_flask: "화염병",
  warding_talisman: "액막이 부적",
  secret_passage: "비밀 통로",
};

/**
 * 수색·상점 카드는 문자열 ID("iron_spear#1") 또는 객체({ id, card_id })로 올 수 있어
 * 기준 ID를 한 곳에서 추출한다.
 */
export function itemIdOf(raw: unknown): string {
  if (typeof raw === "string") return raw.split("#")[0].trim();
  const obj = raw as { id?: unknown; card_id?: unknown } | null;
  return String(obj?.id ?? obj?.card_id ?? raw ?? "").split("#")[0].trim();
}

/**
 * 아이템·카드의 한글 표시 이름을 반환한다.
 * 정적 카탈로그의 name_ko → 단일 사전(ITEM_KO) 순으로 조회하며,
 * 미등록 ID라도 원시 영문 ID가 화면에 새지 않도록 기본 한글 라벨을 반환한다.
 */
export function itemNameKo(
  raw: unknown,
  catalogOrMap?: StaticCatalog | Record<string, string>
): string {
  const base = itemIdOf(raw);
  if (!base) return "장비";

  if (catalogOrMap) {
    if ("classes" in catalogOrMap && Array.isArray(catalogOrMap.classes)) {
      for (const cls of catalogOrMap.classes) {
        for (const eq of cls.starting_equipment) {
          if (eq.id === base && eq.name_ko) return eq.name_ko;
        }
      }
    } else {
      const map = catalogOrMap as Record<string, string>;
      if (map[base]) return map[base];
    }
  }

  return ITEM_KO[base] || "알 수 없는 아이템";
}
