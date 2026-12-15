import type { GameState, HeroState, MapCell, MonsterState, StaticCatalog } from "./types";

export interface ReachableTarget {
  cost: number;
  path: [number, number][];
}

const HERO_KO_MAP: Record<string, { full: string; short: string }> = {
  grisban_the_thirsty: { full: "굶주린 그리스반", short: "그리스반" },
  syndrael: { full: "신드라엘", short: "신드라엘" },
  tomble_burrowell: { full: "톰블 버로웰", short: "톰블" },
  jain_fairwood: { full: "제인 페어우드", short: "제인" },
  avric_albright: { full: "아브릭 올브라이트", short: "아브릭" },
  ashrian: { full: "애쉬리안", short: "애쉬리안" },
  widow_tarha: { full: "과부 타르하", short: "타르하" },
  leoric_of_the_book: { full: "책의 레오릭", short: "레오릭" },
};

/** 영웅 한글 전체 이름 */
export function heroNameKo(
  catalog: StaticCatalog,
  hero: Pick<HeroState, "id"> & Partial<Pick<HeroState, "name">>
): string {
  const mapped = HERO_KO_MAP[hero.id];
  if (mapped) return mapped.full;
  const found = catalog.heroes.find((h) => h.id === hero.id);
  return found?.name_ko || found?.name_en || hero.name || hero.id;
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
  const rankKo = monster.rank === "master" ? "두목" : "부하";
  return `${monster.name} ${rankKo}`;
}

/** 보드 말 위에 짧게 표시할 몬스터 한글 이름 */
export function monsterShortKo(monster: MonsterState): string {
  if (monster.is_mauler) return "마울러";
  const base = monster.name.split(" ")[0] || monster.name;
  return monster.rank === "master" ? `${base}★` : base;
}

/** 상태이상 한글 이름 */
export function conditionNameKo(catalog: StaticCatalog, condId: string): string {
  return catalog.conditions[condId]?.name_ko || condId;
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
