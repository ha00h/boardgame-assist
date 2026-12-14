import React, { useMemo } from "react";
import type { MapCell } from "../lib/types";

interface FantasyBattlemapProps {
  width: number;
  height: number;
  cells: MapCell[];
  showGrid?: boolean;
}

const CELL = 100;

/**
 * 저작권 안전한 오리지널 회화풍 First Blood 배틀맵 (/assets/first_blood_battlemap.jpg).
 * - 플레이 가능한 87칸 영역: 선명한 풀컬러 조명 + 은은한 양피지 격자 + 고대 돌/황금 경계선
 * - 맵 바깥 영역: 어두운 숲 안개(Fog of War) 톤으로 낮춰 연속된 모험 세계관 연출
 */
export const FantasyBattlemap: React.FC<FantasyBattlemapProps> = ({
  width,
  height,
  cells,
  showGrid = true,
}) => {
  const vbW = width * CELL;
  const vbH = height * CELL;

  const { cellSet, outerSegments, waterSegments } = useMemo(() => {
    const set = new Set<string>();
    const wSet = new Set<string>();
    for (const c of cells) {
      set.add(`${c.x},${c.y}`);
      if (c.water) wSet.add(`${c.x},${c.y}`);
    }

    const segs: Array<[number, number, number, number]> = [];
    const wSegs: Array<[number, number, number, number]> = [];
    for (const c of cells) {
      const x0 = c.x * CELL;
      const y0 = c.y * CELL;
      const x1 = x0 + CELL;
      const y1 = y0 + CELL;
      if (!set.has(`${c.x},${c.y - 1}`)) segs.push([x0, y0, x1, y0]);
      if (!set.has(`${c.x + 1},${c.y}`)) segs.push([x1, y0, x1, y1]);
      if (!set.has(`${c.x},${c.y + 1}`)) segs.push([x0, y1, x1, y1]);
      if (!set.has(`${c.x - 1},${c.y}`)) segs.push([x0, y0, x0, y1]);

      if (c.water) {
        if (!wSet.has(`${c.x},${c.y - 1}`)) wSegs.push([x0, y0, x1, y0]);
        if (!wSet.has(`${c.x + 1},${c.y}`)) wSegs.push([x1, y0, x1, y1]);
        if (!wSet.has(`${c.x},${c.y + 1}`)) wSegs.push([x0, y1, x1, y1]);
        if (!wSet.has(`${c.x - 1},${c.y}`)) wSegs.push([x0, y0, x0, y1]);
      }
    }
    return { cellSet: set, outerSegments: segs, waterSegments: wSegs };
  }, [cells]);

  return (
    <svg
      viewBox={`0 0 ${vbW} ${vbH}`}
      className="pointer-events-none absolute inset-0 w-full h-full select-none"
      preserveAspectRatio="none"
    >
      <defs>
        {/* 87칸 정확한 플레이 가능 영역 클립 */}
        <clipPath id="fb-board-clip">
          {cells.map((c) => (
            <rect
              key={`clip-${c.x}-${c.y}`}
              x={c.x * CELL}
              y={c.y * CELL}
              width={CELL + 0.6}
              height={CELL + 0.6}
            />
          ))}
        </clipPath>

        {/* 맵 바깥 숲 안개 비네팅 */}
        <radialGradient id="fb-fog-vignette" cx="50%" cy="50%" r="65%">
          <stop offset="45%" stopColor="#090705" stopOpacity="0.62" />
          <stop offset="100%" stopColor="#050403" stopOpacity="0.88" />
        </radialGradient>

        {/* 출구·입구 은은한 룬 글로우 */}
        <linearGradient id="fb-exit-aura" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#fbbf24" stopOpacity="0.38" />
          <stop offset="100%" stopColor="#fbbf24" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="fb-entrance-aura" x1="100%" y1="50%" x2="0%" y2="50%">
          <stop offset="0%" stopColor="#34d399" stopOpacity="0.28" />
          <stop offset="100%" stopColor="#34d399" stopOpacity="0" />
        </linearGradient>

        {/* 플레이 영역 입체 드롭 섀도우 */}
        <filter id="fb-playable-shadow" x="-6%" y="-6%" width="112%" height="112%">
          <feDropShadow dx="0" dy="8" stdDeviation="12" floodColor="#000000" floodOpacity="0.85" />
        </filter>
      </defs>

      {/* 0) 바깥쪽 배경: 어두운 숲 안개(Fog of War) 속 연속 지형 */}
      <image
        href="/assets/first_blood_battlemap.jpg"
        x={0}
        y={0}
        width={vbW}
        height={vbH}
        preserveAspectRatio="xMidYMid slice"
        opacity="0.32"
      />
      <rect x={0} y={0} width={vbW} height={vbH} fill="url(#fb-fog-vignette)" />

      {/* 1) 87칸 플레이 영역 그림자 */}
      <g filter="url(#fb-playable-shadow)">
        {cells.map((c) => (
          <rect
            key={`sh-${c.x}-${c.y}`}
            x={c.x * CELL}
            y={c.y * CELL}
            width={CELL + 0.5}
            height={CELL + 0.5}
            fill="#0c0a08"
          />
        ))}
      </g>

      {/* 2) 87칸 플레이 영역 내부: 선명한 오리지널 회화풍 배틀맵 */}
      <g clipPath="url(#fb-board-clip)">
        <image
          href="/assets/first_blood_battlemap.jpg"
          x={0}
          y={0}
          width={vbW}
          height={vbH}
          preserveAspectRatio="xMidYMid slice"
        />

        {/* 출구 & 입구 시각 안내 오라 */}
        <rect x={100} y={100} width={200} height={120} fill="url(#fb-exit-aura)" />
        <rect x={900} y={900} width={200} height={200} fill="url(#fb-entrance-aura)" />

        {/* 실제 물(이동 2) 8칸 경계선 — 실물 Descent 보드와 동일한 푸른 수면 테두리 */}
        <g stroke="#38bdf8" strokeOpacity="0.72" strokeWidth={4} strokeLinecap="square">
          {waterSegments.map(([x1, y1, x2, y2], idx) => (
            <line key={`water-rim-${idx}`} x1={x1} y1={y1} x2={x2} y2={y2} />
          ))}
        </g>

        {/* 은은한 양피지 격자선 */}
        {showGrid && (
          <g stroke="#fef3c7" strokeOpacity="0.22" strokeWidth={1.4}>
            {cells.map((c) => {
              const x0 = c.x * CELL;
              const y0 = c.y * CELL;
              return (
                <g key={`g-${c.x}-${c.y}`}>
                  {cellSet.has(`${c.x + 1},${c.y}`) && (
                    <line x1={x0 + CELL} y1={y0} x2={x0 + CELL} y2={y0 + CELL} />
                  )}
                  {cellSet.has(`${c.x},${c.y + 1}`) && (
                    <line x1={x0} y1={y0 + CELL} x2={x0 + CELL} y2={y0 + CELL} />
                  )}
                </g>
              );
            })}
          </g>
        )}

        {/* 구역 이름 각인 (가독성용 어두운 외곽선 + 따뜻한 양피지 색) */}
        <g
          fontFamily="Gowun Batang, Georgia, serif"
          fontWeight="700"
          fontSize="24"
          letterSpacing="2"
          textAnchor="middle"
          stroke="#0c0a08"
          strokeWidth="5"
          paintOrder="stroke"
          fill="#fef3c7"
          fillOpacity="0.82"
        >
          <text x={685} y={48}>불구덩이</text>
          <text x={1095} y={448}>야생 정원</text>
          <text x={200} y={150}>탈출구</text>
          <text x={995} y={942}>입구</text>
        </g>
      </g>

      {/* 3) 87칸 플레이 가능 경계선 (다크스톤 외곽 + 엔틱 골드 림) */}
      <g strokeLinecap="square">
        {outerSegments.map(([x1, y1, x2, y2], idx) => (
          <line
            key={`wall-outer-${idx}`}
            x1={x1}
            y1={y1}
            x2={x2}
            y2={y2}
            stroke="#090705"
            strokeWidth={9}
          />
        ))}
        {outerSegments.map(([x1, y1, x2, y2], idx) => (
          <line
            key={`wall-inner-${idx}`}
            x1={x1}
            y1={y1}
            x2={x2}
            y2={y2}
            stroke="#e2b872"
            strokeOpacity="0.62"
            strokeWidth={2.5}
          />
        ))}
      </g>
    </svg>
  );
};
