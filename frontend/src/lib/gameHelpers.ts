import { ITEM_KO } from "./itemName";
import type { GameState, HeroState, MapCell, MonsterState, StaticCatalog } from "./types";

export interface ReachableTarget {
  cost: number;
  path: [number, number][];
}

export interface InspectedUnit {
  kind: "hero" | "monster";
  id: string;
}

export interface LosLine {
  targetId: string;
  targetName: string;
  from: [number, number];
  to: [number, number];
  distance: number;
  clear: boolean;
  /** 중심선은 벽/피규어에 걸리지만 룰북 모서리-모서리 규칙으로 시야가 열린 경우 */
  cornerOnly?: boolean;
}

export interface AttackLosInfo {
  attackType: "melee" | "ranged";
  maxRange: number;
  attackableCells: Set<string>;
  losLines: LosLine[];
}

export const HERO_KO_MAP: Record<string, { full: string; short: string; en: string }> = {
  grisban_the_thirsty: { full: "굶주린 그리스반", short: "그리스반", en: "Grisban the Thirsty" },
  syndrael: { full: "신드라엘", short: "신드라엘", en: "Syndrael" },
  tomble_burrowell: { full: "톰블 버로웰", short: "톰블", en: "Tomble Burrowell" },
  jain_fairwood: { full: "제인 페어우드", short: "제인", en: "Jain Fairwood" },
  avric_albright: { full: "아브릭 올브라이트", short: "아브릭", en: "Avric Albright" },
  ashrian: { full: "애쉬리안", short: "애쉬리안", en: "Ashrian" },
  widow_tarha: { full: "과부 타르하", short: "타르하", en: "Widow Tarha" },
  leoric_of_the_book: { full: "책의 레오릭", short: "레오릭", en: "Leoric of the Book" },
};

export const HERO_FEAT_KO: Record<string, string> = {
  grisban_the_thirsty: "추가 공격 행동 1회",
  syndrael: "영웅 2명에게 추가 행동 부여",
  tomble_burrowell: "공격 회피 · 피로 회복",
  jain_fairwood: "신속한 도약 (이동 · 공격)",
  avric_albright: "주변 영웅 생명력 치유",
  ashrian: "주변 몬스터 기절",
  widow_tarha: "강력한 원거리 공격 2회",
  leoric_of_the_book: "주변 모든 적에게 마법 피해",
};

export const DIE_COLOR_KO: Record<string, string> = {
  blue: "파랑",
  red: "빨강",
  yellow: "노랑",
  green: "초록",
  gray: "회색",
  brown: "갈색",
  black: "검정",
};

export const CONDITION_KO: Record<string, string> = {
  stunned: "기절",
  poisoned: "중독",
  diseased: "질병",
  immobilized: "이동불가",
};

export const MONSTER_GROUP_KO: Record<string, string> = {
  ettin: "에틴",
  mauler: "에틴 마울러",
  goblin_archer: "고블린 궁수",
  goblin: "고블린 궁수",
  cave_spider: "동굴 거미",
  spider: "동굴 거미",
  splig: "스프릭",
};

export const QUEST_KO_MAP: Record<string, string> = {
  first_blood: "첫 피",
  a_fat_goblin: "뚱뚱한 고블린",
  castle_daerion: "다에리온 성",
  the_cardinals_plight: "추기경의 위기",
  the_masquerade_ball: "가면무도회",
  death_on_the_wing: "날개 위의 죽음",
};

export const ACTION_TYPE_KO: Record<string, string> = {
  move: "이동",
  attack: "공격",
  search: "수색",
  rest: "휴식",
  stand_up: "일어서기",
  revive: "동료 일으키기",
  use_skill: "스킬 사용",
  use_heroic_feat: "영웅 위업",
  use_search_card: "아이템 사용",
  equip: "장비 착용",
  unequip: "장비 해제",
  gain_movement: "피로 이동",
  start_turn: "턴 시작",
  end_turn: "턴 종료",
  overlord_turn: "어둠의 군주 턴",
};

export const ATTRIBUTE_KO: Record<string, string> = {
  might: "힘",
  knowledge: "지력",
  willpower: "정신력",
  awareness: "감지력",
};

/** 주사위 색상 한글 이름 */
export function dieNameKo(color: string): string {
  return DIE_COLOR_KO[color] || "주사위";
}

/** 퀘스트 한글 이름 */
export function questNameKo(questId?: string | null): string {
  if (!questId) return "첫 피";
  return QUEST_KO_MAP[questId] || "모험";
}

/** 액션 타입 한글 이름 */
export function actionTypeKo(type: string): string {
  return ACTION_TYPE_KO[type] || "행동";
}

/** 영웅 한글 전체 이름 */
export function heroNameKo(
  catalog: StaticCatalog,
  hero: Pick<HeroState, "id"> & Partial<Pick<HeroState, "name">>
): string {
  const mapped = HERO_KO_MAP[hero.id];
  if (mapped) return mapped.full;
  const found = catalog.heroes.find((h) => h.id === hero.id);
  return found?.name_ko || "영웅";
}

/** 영웅 ID만으로 한글 전체 이름 조회 */
export function heroNameFromId(heroId: string): string {
  return HERO_KO_MAP[heroId]?.full || "영웅";
}

/** 보드 말 위에 짧게 표시할 영웅 한글 이름 (예: "굶주린 그리스반" -> "그리스반") */
export function heroShortKo(
  catalog: StaticCatalog,
  hero: Pick<HeroState, "id"> & Partial<Pick<HeroState, "name">>
): string {
  const mapped = HERO_KO_MAP[hero.id];
  if (mapped) return mapped.short;
  const full = heroNameKo(catalog, hero);
  const parts = full.trim().split(/\s+/);
  return parts[0] || full;
}

/** 몬스터 한글 표시 이름 */
export function monsterNameKo(monster: MonsterState): string {
  if (monster.is_mauler) return "에틴 마울러";
  const rankKo =
    monster.rank === "master"
      ? "두목"
      : monster.rank === "lieutenant"
        ? "부관"
        : "부하";
  return `${monster.name} ${rankKo}`;
}

/** 몬스터 ID(또는 이미 제거된 몬스터 ID)에서 한글 표시 이름 추론 */
export function monsterNameFromId(monsterId: string, state?: GameState | null): string {
  const found = state?.monsters?.[monsterId];
  if (found) return monsterNameKo(found);
  const lower = monsterId.toLowerCase();
  if (lower.includes("mauler") || lower === "ettin_1") return "에틴 마울러";
  if (lower.startsWith("ettin")) return "에틴";
  if (lower.startsWith("goblin")) return "고블린 궁수";
  if (lower.includes("spider")) return "동굴 거미";
  if (lower.startsWith("splig")) return "스프릭";
  return "몬스터";
}

/** 보드 말 위에 짧게 표시할 몬스터 한글 이름 */
export function monsterShortKo(monster: MonsterState): string {
  if (monster.is_mauler) return "마울러";
  const base = monster.name.split(" ")[0] || monster.name;
  return monster.rank === "master" ? `${base}★` : base;
}

/** 세션에 저장된 원정대 이름 조회 (없으면 기본값 반환) */
export function getPartyName(sessionId?: number | null, fallback = "원정대"): string {
  try {
    if (sessionId !== undefined && sessionId !== null) {
      const saved = localStorage.getItem(`party-name-${sessionId}`);
      if (saved && saved.trim()) return saved.trim();
    }
    const pending = localStorage.getItem("party-name-pending");
    if (pending && pending.trim()) return pending.trim();
  } catch {
    // localStorage 미지원 환경 무시
  }
  return fallback;
}

/** 상태이상 한글 이름 */
export function conditionNameKo(catalog: StaticCatalog, condId: string): string {
  return catalog.conditions[condId]?.name_ko || CONDITION_KO[condId] || "상태이상";
}

/**
 * 백엔드 이벤트 문구에서 영문 영웅명·원시 ID·내부 표기를 화면용 한글로 정제한다.
 * 시스템 로직이나 저장 데이터는 건드리지 않고 UI 표시 선에서만 변환한다.
 */
export function localizeEventText(raw?: string | null): string {
  if (!raw || !raw.trim()) return "";
  let text = raw;

  // 1) 영문 영웅 공식명 / 영웅 ID → 한글 이름
  for (const [id, info] of Object.entries(HERO_KO_MAP)) {
    if (text.includes(info.en)) text = text.split(info.en).join(info.full);
    if (text.includes(id)) text = text.split(id).join(info.full);
  }

  // 2) 몬스터 이름 뒤 괄호 원시 ID 제거 (예: "고블린 궁수(goblin_archer_1)" → "고블린 궁수")
  text = text.replace(/\s*\((?:goblin_archer|ettin|cave_spider|splig)_\d+\)/g, "");
  // 단독으로 남은 몬스터 원시 ID 치환
  text = text.replace(/\bettin_1\b/g, "에틴 마울러");
  text = text.replace(/\bettin_\d+\b/g, "에틴");
  text = text.replace(/\bgoblin_archer_\d+\b/g, "고블린 궁수");
  text = text.replace(/\bcave_spider_\d+\b/g, "동굴 거미");
  text = text.replace(/\bsplig_\d+\b/g, "스프릭");

  // 3) 퀘스트·속성·아이템·상태이상 원시 ID 치환
  for (const [qid, qko] of Object.entries(QUEST_KO_MAP)) {
    text = text.replace(new RegExp(`\\b${qid}\\b`, "g"), qko);
  }
  for (const [attr, ko] of Object.entries(ATTRIBUTE_KO)) {
    text = text.replace(new RegExp(`\\b${attr}\\b`, "g"), ko);
  }
  for (const [iid, ko] of Object.entries(ITEM_KO)) {
    text = text.replace(new RegExp(`\\b${iid}\\b`, "g"), ko);
  }
  for (const [cid, ko] of Object.entries(CONDITION_KO)) {
    text = text.replace(new RegExp(`\\b${cid}\\b`, "g"), ko);
  }

  // 4) 영문/내부 표현 정리
  text = text.replace(/\bFirst Blood\b/g, "첫 피");
  text = text.replace(/\bRange\b/g, "사거리");
  text = text.replace(/오버로드/g, "어둠의 군주");
  text = text.replace(/\s*\((?:TODO|애매)\)/g, "");
  return text.trim();
}

/**
 * 현재 활성 영웅이 1회 이동(또는 남은 이동 점수)으로 도달 가능한 모든 칸과 최단 경로를 계산한다.
 * - 대각선 이동 허용
 * - 물 칸 이동 비용 2, 일반 칸 1
 * - 아군 영웅 칸은 통과 가능(단, 멈출 수 없음), 몬스터 칸은 통과 불가
 */
export function computeReachableCells(
  cells: MapCell[],
  state: GameState,
  hero: HeroState | undefined
): Map<string, ReachableTarget> {
  const result = new Map<string, ReachableTarget>();
  if (!hero || !hero.position || hero.knocked_out) return result;
  if (state.phase !== "hero_turn" || state.active !== hero.id) return result;

  const budget =
    state.movement_points > 0
      ? state.movement_points
      : state.actions_left > 0
        ? hero.speed
        : 0;
  if (budget <= 0) return result;

  const cellMap = new Map<string, MapCell>();
  for (const c of cells) cellMap.set(`${c.x},${c.y}`, c);

  const heroOccupied = new Set<string>();
  for (const h of Object.values(state.heroes)) {
    if (h.id !== hero.id && h.position && !h.knocked_out) {
      heroOccupied.add(`${h.position[0]},${h.position[1]}`);
    }
  }

  const monsterOccupied = new Set<string>();
  for (const m of Object.values(state.monsters)) {
    const occ = m.cells?.length ? m.cells : [m.position];
    for (const [cx, cy] of occ) monsterOccupied.add(`${cx},${cy}`);
  }

  const startKey = `${hero.position[0]},${hero.position[1]}`;
  const bestCost = new Map<string, number>([[startKey, 0]]);
  const parent = new Map<string, string>();
  const pq: Array<{ cost: number; x: number; y: number }> = [
    { cost: 0, x: hero.position[0], y: hero.position[1] },
  ];

  while (pq.length > 0) {
    pq.sort((a, b) => a.cost - b.cost);
    const cur = pq.shift()!;
    const curKey = `${cur.x},${cur.y}`;
    if (cur.cost > (bestCost.get(curKey) ?? Infinity)) continue;

    for (let dx = -1; dx <= 1; dx++) {
      for (let dy = -1; dy <= 1; dy++) {
        if (dx === 0 && dy === 0) continue;
        const nx = cur.x + dx;
        const ny = cur.y + dy;
        const nKey = `${nx},${ny}`;
        const cell = cellMap.get(nKey);
        if (!cell) continue;
        if (monsterOccupied.has(nKey)) continue;
        const stepCost = cell.water ? 2 : 1;
        const newCost = cur.cost + stepCost;
        if (newCost > budget) continue;
        if (newCost < (bestCost.get(nKey) ?? Infinity)) {
          bestCost.set(nKey, newCost);
          parent.set(nKey, curKey);
          pq.push({ cost: newCost, x: nx, y: ny });
        }
      }
    }
  }

  for (const [key, cost] of bestCost.entries()) {
    if (key === startKey) continue;
    if (heroOccupied.has(key) || monsterOccupied.has(key)) continue;
    const path: [number, number][] = [];
    let k: string | undefined = key;
    while (k && k !== startKey) {
      const [xs, ys] = k.split(",");
      path.push([Number(xs), Number(ys)]);
      k = parent.get(k);
    }
    path.reverse();
    result.set(key, { cost, path });
  }
  return result;
}

/** 임의의 영웅 또는 몬스터(1×1 및 2×2 대형 포함)의 이동 가능 칸과 최소 이동 비용을 계산한다. */
export function computeUnitReachableCells(
  cells: MapCell[],
  state: GameState,
  unit: InspectedUnit | null
): Map<string, ReachableTarget> {
  const result = new Map<string, ReachableTarget>();
  if (!unit) return result;

  const cellMap = new Map<string, MapCell>();
  for (const c of cells) cellMap.set(`${c.x},${c.y}`, c);

  if (unit.kind === "hero") {
    const hero = state.heroes[unit.id];
    if (!hero || !hero.position || hero.knocked_out) return result;
    const isActiveHero = state.phase === "hero_turn" && state.active === hero.id;
    const budget =
      isActiveHero && state.movement_points > 0 ? state.movement_points : hero.speed;
    if (budget <= 0) return result;

    const heroOccupied = new Set<string>();
    for (const h of Object.values(state.heroes)) {
      if (h.id !== hero.id && h.position && !h.knocked_out) {
        heroOccupied.add(`${h.position[0]},${h.position[1]}`);
      }
    }
    const monsterOccupied = new Set<string>();
    for (const m of Object.values(state.monsters)) {
      const occ = m.cells?.length ? m.cells : [m.position];
      for (const [cx, cy] of occ) monsterOccupied.add(`${cx},${cy}`);
    }

    const startKey = `${hero.position[0]},${hero.position[1]}`;
    const bestCost = new Map<string, number>([[startKey, 0]]);
    const parent = new Map<string, string>();
    const pq: Array<{ cost: number; x: number; y: number }> = [
      { cost: 0, x: hero.position[0], y: hero.position[1] },
    ];

    while (pq.length > 0) {
      pq.sort((a, b) => a.cost - b.cost);
      const cur = pq.shift()!;
      const curKey = `${cur.x},${cur.y}`;
      if (cur.cost > (bestCost.get(curKey) ?? Infinity)) continue;

      for (let dx = -1; dx <= 1; dx++) {
        for (let dy = -1; dy <= 1; dy++) {
          if (dx === 0 && dy === 0) continue;
          const nx = cur.x + dx;
          const ny = cur.y + dy;
          const nKey = `${nx},${ny}`;
          const cell = cellMap.get(nKey);
          if (!cell || monsterOccupied.has(nKey)) continue;
          const newCost = cur.cost + (cell.water ? 2 : 1);
          if (newCost > budget) continue;
          if (newCost < (bestCost.get(nKey) ?? Infinity)) {
            bestCost.set(nKey, newCost);
            parent.set(nKey, curKey);
            pq.push({ cost: newCost, x: nx, y: ny });
          }
        }
      }
    }

    for (const [key, cost] of bestCost.entries()) {
      if (key === startKey || heroOccupied.has(key) || monsterOccupied.has(key)) continue;
      const path: [number, number][] = [];
      let k: string | undefined = key;
      while (k && k !== startKey) {
        const [xs, ys] = k.split(",");
        path.push([Number(xs), Number(ys)]);
        k = parent.get(k);
      }
      path.reverse();
      result.set(key, { cost, path });
    }
    return result;
  }

  // 몬스터 이동 범위 계산 (1×1 또는 2×2 대형 지원)
  const monster = state.monsters[unit.id];
  if (!monster) return result;
  const budget = monster.speed;
  if (budget <= 0) return result;

  const occupied = monster.cells?.length ? monster.cells : [monster.position];
  const minX = Math.min(...occupied.map((p) => p[0]));
  const maxX = Math.max(...occupied.map((p) => p[0]));
  const minY = Math.min(...occupied.map((p) => p[1]));
  const maxY = Math.max(...occupied.map((p) => p[1]));
  const spanX = maxX - minX + 1;
  const spanY = maxY - minY + 1;
  const ownKeys = new Set(occupied.map(([x, y]) => `${x},${y}`));

  const heroOccupied = new Set<string>();
  for (const h of Object.values(state.heroes)) {
    if (h.position && !h.knocked_out) {
      heroOccupied.add(`${h.position[0]},${h.position[1]}`);
    }
  }
  const otherMonsters = new Set<string>();
  for (const m of Object.values(state.monsters)) {
    if (m.id === monster.id) continue;
    const occ = m.cells?.length ? m.cells : [m.position];
    for (const [cx, cy] of occ) otherMonsters.add(`${cx},${cy}`);
  }

  const startKey = `${minX},${minY}`;
  const bestAnchorCost = new Map<string, number>([[startKey, 0]]);
  const pq: Array<{ cost: number; x: number; y: number }> = [{ cost: 0, x: minX, y: minY }];

  while (pq.length > 0) {
    pq.sort((a, b) => a.cost - b.cost);
    const cur = pq.shift()!;
    const curKey = `${cur.x},${cur.y}`;
    if (cur.cost > (bestAnchorCost.get(curKey) ?? Infinity)) continue;

    for (let dx = -1; dx <= 1; dx++) {
      for (let dy = -1; dy <= 1; dy++) {
        if (dx === 0 && dy === 0) continue;
        const nx = cur.x + dx;
        const ny = cur.y + dy;
        const nKey = `${nx},${ny}`;

        let valid = true;
        let entersWater = false;
        for (let ox = 0; ox < spanX; ox++) {
          for (let oy = 0; oy < spanY; oy++) {
            const fk = `${nx + ox},${ny + oy}`;
            const c = cellMap.get(fk);
            if (!c || heroOccupied.has(fk)) {
              valid = false;
              break;
            }
            if (spanX > 1 || spanY > 1) {
              if (otherMonsters.has(fk)) {
                valid = false;
                break;
              }
            }
            if (c.water) entersWater = true;
          }
          if (!valid) break;
        }
        if (!valid) continue;

        const newCost = cur.cost + (entersWater ? 2 : 1);
        if (newCost > budget) continue;
        if (newCost < (bestAnchorCost.get(nKey) ?? Infinity)) {
          bestAnchorCost.set(nKey, newCost);
          pq.push({ cost: newCost, x: nx, y: ny });
        }
      }
    }
  }

  // 도달 가능한 발자국 칸들에 최소 비용 기록
  for (const [anchorKey, cost] of bestAnchorCost.entries()) {
    if (anchorKey === startKey) continue;
    const [ax, ay] = anchorKey.split(",").map(Number);
    let canStop = true;
    for (let ox = 0; ox < spanX; ox++) {
      for (let oy = 0; oy < spanY; oy++) {
        const fk = `${ax + ox},${ay + oy}`;
        if (otherMonsters.has(fk) || heroOccupied.has(fk)) {
          canStop = false;
          break;
        }
      }
    }
    if (!canStop) continue;

    for (let ox = 0; ox < spanX; ox++) {
      for (let oy = 0; oy < spanY; oy++) {
        const fk = `${ax + ox},${ay + oy}`;
        if (ownKeys.has(fk)) continue;
        const existing = result.get(fk);
        if (!existing || cost < existing.cost) {
          result.set(fk, { cost, path: [[ax + ox, ay + oy]] });
        }
      }
    }
  }
  return result;
}

/** 유닛의 공격 유형(근접/원거리)과 최대 사거리를 계산한다. */
export function getUnitAttackProfile(
  catalog: StaticCatalog,
  state: GameState,
  unit: InspectedUnit
): { attackType: "melee" | "ranged"; maxRange: number } {
  let attackType: "melee" | "ranged" = "melee";
  let diceColors: string[] = [];

  if (unit.kind === "hero") {
    const hero = state.heroes[unit.id];
    const cls = hero ? catalog.classes.find((c) => c.id === hero.class_id) : undefined;
    const weapon = cls?.starting_equipment.find((eq) => eq.attack_type || eq.attack?.length);
    if (weapon?.attack_type === "ranged") attackType = "ranged";
    diceColors = weapon?.attack ?? [];
  } else {
    const monster = state.monsters[unit.id];
    if (monster?.attack_type === "ranged") attackType = "ranged";
    diceColors = monster?.attack ?? [];
  }

  if (attackType === "melee") {
    return { attackType: "melee", maxRange: 1 };
  }

  let maxRange = 0;
  for (const color of diceColors) {
    const die = catalog.dice[color];
    if (!die) continue;
    const dieMax = Math.max(0, ...die.faces.map((f) => f.range ?? 0));
    maxRange += dieMax;
  }
  return { attackType: "ranged", maxRange: maxRange > 0 ? maxRange : 6 };
}

/**
 * Descent 2nd 룰북 + 백엔드 엔진(grid.py)과 100% 동일한 시야선(LOS) 판정:
 * - 선분 p→q 와 닫힌 정사각형 [cx, cx+1] × [cy, cy+1] 의 교차 구간 [t0, t1] 계산 (Liang-Barsky)
 * - 벽/피규어 칸의 내부를 통과하거나 가장자리를 따라가면(t0 < t1) 차단
 * - 오직 칸의 모서리 한 점(t0 === t1)만 스치는 경우 통과
 */
const LOS_EPS = 1e-9;

function clipSegmentBox(
  px: number,
  py: number,
  qx: number,
  qy: number,
  cx: number,
  cy: number
): [number, number] | null {
  let t0 = 0;
  let t1 = 1;
  const checks: Array<[number, number, number, number]> = [
    [cx, cx + 1, px, qx - px],
    [cy, cy + 1, py, qy - py],
  ];
  for (const [lo, hi, p0, d] of checks) {
    if (Math.abs(d) < LOS_EPS) {
      if (p0 < lo - LOS_EPS || p0 > hi + LOS_EPS) return null;
      continue;
    }
    let ta = (lo - p0) / d;
    let tb = (hi - p0) / d;
    if (ta > tb) {
      const tmp = ta;
      ta = tb;
      tb = tmp;
    }
    t0 = Math.max(t0, ta);
    t1 = Math.min(t1, tb);
    if (t0 > t1 + LOS_EPS) return null;
  }
  return [t0, t1];
}

function isSegmentFreeOfWall(
  px: number,
  py: number,
  qx: number,
  qy: number,
  wx: number,
  wy: number
): boolean {
  const hit = clipSegmentBox(px, py, qx, qy, wx, wy);
  if (!hit) return true;
  const [t0, t1] = hit;
  // 한 점만 닿는 경우: 그 점이 벽 칸의 꼭짓점이면 통과
  if (Math.abs(t1 - t0) < 1e-7) {
    const ix = px + (qx - px) * t0;
    const iy = py + (qy - py) * t0;
    const onXCorner = Math.abs(ix - wx) < 1e-6 || Math.abs(ix - (wx + 1)) < 1e-6;
    const onYCorner = Math.abs(iy - wy) < 1e-6 || Math.abs(iy - (wy + 1)) < 1e-6;
    return onXCorner && onYCorner;
  }
  return false;
}

/**
 * 시야선이 열려 있으면 실제로 통과하는 직선 좌표([from, to])를 반환하고, 막혀 있으면 null을 반환한다.
 * (백엔드 grid.py의 QuestMap.los_walls + line_of_sight 로직과 동일)
 */
export function findClearLosSegment(
  fromCells: [number, number][],
  toCells: [number, number][],
  wallCoords: [number, number][]
): [[number, number], [number, number]] | null {
  const ignoreKeys = new Set<string>([
    ...fromCells.map(([x, y]) => `${x},${y}`),
    ...toCells.map(([x, y]) => `${x},${y}`),
  ]);
  const activeWalls = wallCoords.filter(([wx, wy]) => !ignoreKeys.has(`${wx},${wy}`));

  // 1) 중심-중심 선분이 뚫려 있으면 시각적으로 가장 자연스러운 중심선 우선 사용
  const fc = centerOfCells(fromCells);
  const tc = centerOfCells(toCells);
  if (activeWalls.every(([wx, wy]) => isSegmentFreeOfWall(fc[0], fc[1], tc[0], tc[1], wx, wy))) {
    return [fc, tc];
  }

  // 2) 룰북 코너-투-코너 검사 (엔진 grid.py와 동일)
  for (const [fx, fy] of fromCells) {
    for (const [tx, ty] of toCells) {
      if (Math.max(Math.abs(fx - tx), Math.abs(fy - ty)) <= 1) {
        return [
          [fx + 0.5, fy + 0.5],
          [tx + 0.5, ty + 0.5],
        ];
      }
      for (const ox1 of [0, 1]) {
        for (const oy1 of [0, 1]) {
          for (const ox2 of [0, 1]) {
            for (const oy2 of [0, 1]) {
              const px = fx + ox1;
              const py = fy + oy1;
              const qx = tx + ox2;
              const qy = ty + oy2;
              if (activeWalls.every(([wx, wy]) => isSegmentFreeOfWall(px, py, qx, qy, wx, wy))) {
                return [
                  [px, py],
                  [qx, qy],
                ];
              }
            }
          }
        }
      }
    }
  }
  return null;
}

export function hasLineOfSight(
  fromCells: [number, number][],
  toCells: [number, number][],
  wallCoords: [number, number][]
): boolean {
  return findClearLosSegment(fromCells, toCells, wallCoords) !== null;
}

function minChebyshevDist(a: [number, number][], b: [number, number][]): number {
  let best = Infinity;
  for (const [x1, y1] of a) {
    for (const [x2, y2] of b) {
      const d = Math.max(Math.abs(x1 - x2), Math.abs(y1 - y2));
      if (d < best) best = d;
    }
  }
  return best;
}

function centerOfCells(cells: [number, number][]): [number, number] {
  const sx = cells.reduce((acc, [x]) => acc + x + 0.5, 0);
  const sy = cells.reduce((acc, [, y]) => acc + y + 0.5, 0);
  return [sx / cells.length, sy / cells.length];
}

/** 선택된 유닛의 공격 가능 칸(사거리 + 시야선)과 적군 대상 시야선(LOS) 목록을 계산한다. */
export function computeAttackAndLos(
  catalog: StaticCatalog,
  state: GameState,
  cells: MapCell[],
  unit: InspectedUnit | null
): AttackLosInfo | null {
  if (!unit) return null;
  const cellMap = new Map<string, MapCell>();
  for (const c of cells) cellMap.set(`${c.x},${c.y}`, c);

  let fromCells: [number, number][] = [];
  if (unit.kind === "hero") {
    const h = state.heroes[unit.id];
    if (!h?.position || h.knocked_out) return null;
    fromCells = [h.position];
  } else {
    const m = state.monsters[unit.id];
    if (!m) return null;
    fromCells = m.cells?.length ? m.cells : [m.position];
  }

  // 맵 외곽(벽) 칸 + 피규어 점유 칸을 모두 벽 목록으로 구성 (grid.py QuestMap.los_walls와 동일)
  const wallKeySet = new Set<string>();
  const wallCoords: [number, number][] = [];
  const addWall = (x: number, y: number) => {
    const k = `${x},${y}`;
    if (!wallKeySet.has(k)) {
      wallKeySet.add(k);
      wallCoords.push([x, y]);
    }
  };

  for (let y = 0; y < catalog.map.height; y++) {
    for (let x = 0; x < catalog.map.width; x++) {
      if (!cellMap.has(`${x},${y}`)) addWall(x, y);
    }
  }
  for (const h of Object.values(state.heroes)) {
    if (h.position && !h.knocked_out) addWall(h.position[0], h.position[1]);
  }
  for (const m of Object.values(state.monsters)) {
    const occ = m.cells?.length ? m.cells : [m.position];
    for (const [cx, cy] of occ) addWall(cx, cy);
  }

  const { attackType, maxRange } = getUnitAttackProfile(catalog, state, unit);
  const attackableCells = new Set<string>();
  const ownKeys = new Set(fromCells.map(([x, y]) => `${x},${y}`));

  for (const c of cells) {
    const key = `${c.x},${c.y}`;
    if (ownKeys.has(key)) continue;
    const dist = minChebyshevDist(fromCells, [[c.x, c.y]]);
    if (dist > maxRange) continue;
    if (dist <= 1 || hasLineOfSight(fromCells, [[c.x, c.y]], wallCoords)) {
      attackableCells.add(key);
    }
  }

  const fromCenter = centerOfCells(fromCells);
  const losLines: LosLine[] = [];

  const evalLos = (targetCells: [number, number][], distance: number) => {
    const toCenter = centerOfCells(targetCells);
    if (distance <= 1) {
      return { to: toCenter, clear: true, cornerOnly: false };
    }
    const ignoreKeys = new Set<string>([
      ...fromCells.map(([x, y]) => `${x},${y}`),
      ...targetCells.map(([x, y]) => `${x},${y}`),
    ]);
    const activeWalls = wallCoords.filter(([wx, wy]) => !ignoreKeys.has(`${wx},${wy}`));
    const centerClear = activeWalls.every(([wx, wy]) =>
      isSegmentFreeOfWall(fromCenter[0], fromCenter[1], toCenter[0], toCenter[1], wx, wy)
    );
    if (centerClear) {
      return { to: toCenter, clear: true, cornerOnly: false };
    }
    const cornerClear = findClearLosSegment(fromCells, targetCells, wallCoords) !== null;
    return { to: toCenter, clear: cornerClear, cornerOnly: cornerClear };
  };

  if (unit.kind === "hero") {
    for (const m of Object.values(state.monsters)) {
      const targetCells = m.cells?.length ? m.cells : [m.position];
      const distance = minChebyshevDist(fromCells, targetCells);
      if (distance > maxRange) continue;
      const res = evalLos(targetCells, distance);
      losLines.push({
        targetId: m.id,
        targetName: monsterShortKo(m),
        from: fromCenter,
        to: res.to,
        distance,
        clear: res.clear,
        cornerOnly: res.cornerOnly,
      });
    }
  } else {
    for (const h of Object.values(state.heroes)) {
      if (!h.position || h.knocked_out) continue;
      const targetCells: [number, number][] = [h.position];
      const distance = minChebyshevDist(fromCells, targetCells);
      if (distance > maxRange) continue;
      const res = evalLos(targetCells, distance);
      losLines.push({
        targetId: h.id,
        targetName: heroShortKo(catalog, h),
        from: fromCenter,
        to: res.to,
        distance,
        clear: res.clear,
        cornerOnly: res.cornerOnly,
      });
    }
  }

  return { attackType, maxRange, attackableCells, losLines };
}
