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
