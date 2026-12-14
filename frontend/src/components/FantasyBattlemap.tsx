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
 * 저작권 100% 안전한 오리지널 탑다운 다크 판타지 배틀맵 (First Blood 13×12).
 * 각 지형(불구덩이 8A, 강물 12A, 야생 정원 26A, 매복로 9A, 입구/출구)을
 * 실제 87칸 실루엣에 맞춰 정밀하게 렌더링한다.
 */
export const FantasyBattlemap: React.FC<FantasyBattlemapProps> = ({
  width,
  height,
  cells,
  showGrid = true,
}) => {
  const vbW = width * CELL;
  const vbH = height * CELL;

  const { cellSet, outerSegments } = useMemo(() => {
    const set = new Set<string>();
    for (const c of cells) set.add(`${c.x},${c.y}`);

    // 외곽 벽 선분 계산 (맵 바깥 경계에만 두꺼운 돌/숲 테두리)
    const segs: Array<[number, number, number, number]> = [];
    for (const c of cells) {
      const x0 = c.x * CELL;
      const y0 = c.y * CELL;
      const x1 = x0 + CELL;
      const y1 = y0 + CELL;
      if (!set.has(`${c.x},${c.y - 1}`)) segs.push([x0, y0, x1, y0]);
      if (!set.has(`${c.x + 1},${c.y}`)) segs.push([x1, y0, x1, y1]);
      if (!set.has(`${c.x},${c.y + 1}`)) segs.push([x0, y1, x1, y1]);
      if (!set.has(`${c.x - 1},${c.y}`)) segs.push([x0, y0, x0, y1]);
    }
    return { cellSet: set, outerSegments: segs };
  }, [cells]);

  return (
    <svg
      viewBox={`0 0 ${vbW} ${vbH}`}
      className="pointer-events-none absolute inset-0 w-full h-full select-none"
      preserveAspectRatio="none"
    >
      <defs>
        {/* 87칸 정확한 맵 실루엣 클립 */}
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

        {/* 종이/흙 질감 노이즈 */}
        <filter id="fb-earth-grain" x="0%" y="0%" width="100%" height="100%">
          <feTurbulence
            type="fractalNoise"
            baseFrequency="0.035"
            numOctaves={4}
            seed={17}
            result="noise"
          />
          <feColorMatrix
            type="matrix"
            values="0.22 0 0 0 0.08  0 0.20 0 0 0.07  0 0 0.14 0 0.04  0 0 0 0.34 0"
          />
        </filter>

        {/* 보드 전체 입체 그림자 */}
        <filter id="fb-board-shadow" x="-8%" y="-8%" width="116%" height="116%">
          <feDropShadow dx="0" dy="14" stdDeviation="16" floodColor="#000000" floodOpacity="0.85" />
        </filter>

        {/* 불구덩이 모닥불 빛 */}
        <radialGradient id="fb-fire-glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#fde047" stopOpacity="0.95" />
          <stop offset="22%" stopColor="#f97316" stopOpacity="0.72" />
          <stop offset="55%" stopColor="#b91c1c" stopOpacity="0.32" />
          <stop offset="100%" stopColor="#451a03" stopOpacity="0" />
        </radialGradient>

        {/* 물 웅덩이 그라데이션 */}
        <radialGradient id="fb-water-pool" cx="46%" cy="48%" r="54%">
          <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.72" />
          <stop offset="45%" stopColor="#0e7490" stopOpacity="0.82" />
          <stop offset="82%" stopColor="#164e63" stopOpacity="0.92" />
          <stop offset="100%" stopColor="#0f2933" stopOpacity="0.95" />
        </radialGradient>

        {/* 야생 정원 이끼/수풀 빛 */}
        <radialGradient id="fb-garden-glow" cx="50%" cy="50%" r="52%">
          <stop offset="0%" stopColor="#4d7c0f" stopOpacity="0.45" />
          <stop offset="65%" stopColor="#1a2e05" stopOpacity="0.35" />
          <stop offset="100%" stopColor="#142309" stopOpacity="0" />
        </radialGradient>

        {/* 출구 황금빛 */}
        <linearGradient id="fb-exit-glow" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#fbbf24" stopOpacity="0.45" />
          <stop offset="100%" stopColor="#78350f" stopOpacity="0" />
        </linearGradient>

        {/* 입구 에메랄드 빛 */}
        <linearGradient id="fb-entrance-glow" x1="100%" y1="50%" x2="0%" y2="50%">
          <stop offset="0%" stopColor="#34d399" stopOpacity="0.32" />
          <stop offset="100%" stopColor="#064e3b" stopOpacity="0" />
        </linearGradient>
      </defs>

      {/* 0) 테이블 위 보드 그림자 실루엣 */}
      <g filter="url(#fb-board-shadow)">
        {cells.map((c) => (
          <rect
            key={`sh-${c.x}-${c.y}`}
            x={c.x * CELL}
            y={c.y * CELL}
            width={CELL + 0.5}
            height={CELL + 0.5}
            fill="#14110e"
          />
        ))}
      </g>

      {/* 1) 실제 맵 아트 (87칸 내부 클립) */}
      <g clipPath="url(#fb-board-clip)">
        {/* 베이스 어두운 숲 토양 */}
        <rect x={0} y={0} width={vbW} height={vbH} fill="#2c241b" />

        {/* 이끼/숲 잔디 영역 (각 방 가장자리) */}
        <g opacity="0.88">
          {/* 불구덩이 8A 주변 숲 이끼 */}
          <ellipse cx={680} cy={170} rx={250} ry={200} fill="#2a391f" />
          <ellipse cx={700} cy={180} rx={165} ry={135} fill="#3d3022" />
          {/* 야생 정원 26A 숲 바닥 */}
          <ellipse cx={1080} cy={580} rx={240} ry={220} fill="#253b1b" />
          <ellipse cx={1090} cy={570} rx={180} ry={155} fill="url(#fb-garden-glow)" />
          {/* 하단 매복로 9A 이끼 숲 */}
          <ellipse cx={680} cy={980} rx={270} ry={220} fill="#2b3a1e" />
          <ellipse cx={970} cy={990} rx={160} ry={120} fill="#26371c" />
          {/* 좌측 강변 12A 이끼 */}
          <ellipse cx={180} cy={580} rx={240} ry={260} fill="#243525" />
        </g>

        {/* 중앙 십자 흙길 (입구 -> 매복로 -> 중앙 교차로 -> 불구덩이 / 야생정원 / 강변 / 출구) */}
        <g strokeLinecap="round" strokeLinejoin="round" fill="none">
          {/* 남북 주도로 */}
          <path
            d="M 670 1050 C 660 880, 690 740, 680 580 C 675 430, 690 300, 680 180"
            stroke="#4a3a28"
            strokeWidth={118}
            opacity="0.88"
          />
          <path
            d="M 670 1050 C 660 880, 690 740, 680 580 C 675 430, 690 300, 680 180"
            stroke="#5c4932"
            strokeWidth={66}
            opacity="0.55"
          />
          {/* 동서 교차로 */}
          <path
            d="M 190 580 C 370 590, 520 570, 680 580 C 830 585, 980 565, 1180 580"
            stroke="#4a3a28"
            strokeWidth={112}
            opacity="0.85"
          />
          <path
            d="M 190 580 C 370 590, 520 570, 680 580 C 830 585, 980 565, 1180 580"
            stroke="#5c4932"
            strokeWidth={58}
            opacity="0.48"
          />
          {/* 입구 진입로 */}
          <path
            d="M 1060 990 C 920 990, 810 980, 680 990"
            stroke="#4a3a28"
            strokeWidth={96}
            opacity="0.86"
          />
          {/* 출구 북쪽 길 */}
          <path
            d="M 200 540 C 200 410, 200 280, 200 130"
            stroke="#3f3a34"
            strokeWidth={115}
            opacity="0.85"
          />
        </g>

        {/* === 랜드마크 1: 좌측 강물 / 연못 (12A water cells: x 1..3, y 4..6) === */}
        <g>
          {/* 모래/자갈 강변 테두리 */}
          <path
            d="M 92 420 C 95 390, 275 392, 305 425 C 330 455, 398 485, 405 565 C 410 645, 385 698, 300 704 C 220 710, 112 708, 96 665 C 82 620, 86 480, 92 420 Z"
            fill="#1b2b2e"
            stroke="#4b5a4d"
            strokeWidth={8}
          />
          {/* 깊은 물 본체 */}
          <path
            d="M 108 435 C 115 410, 265 412, 290 440 C 315 470, 382 495, 388 565 C 392 630, 368 684, 292 688 C 218 692, 124 690, 112 655 C 100 615, 102 485, 108 435 Z"
            fill="url(#fb-water-pool)"
          />
          {/* 물결 하이라이트 */}
          <g stroke="#bae6fd" strokeLinecap="round" fill="none" opacity="0.42">
            <path d="M 145 475 Q 195 458 245 478" strokeWidth={4} />
            <path d="M 132 540 Q 205 520 278 545" strokeWidth={4.5} />
            <path d="M 165 605 Q 245 588 335 610" strokeWidth={4} />
            <path d="M 150 652 Q 220 638 295 655" strokeWidth={3.5} />
            <path d="M 275 512 Q 325 505 362 528" strokeWidth={3} />
          </g>
          {/* 물속 바위 & 잠긴 나무 잔해 */}
          <ellipse cx={230} cy={565} rx={26} ry={18} fill="#1e3a4c" opacity="0.7" />
          <ellipse cx={165} cy={622} rx={16} ry={11} fill="#1e3a4c" opacity="0.65" />
          <path d="M 248 540 L 292 588" stroke="#473828" strokeWidth={8} strokeLinecap="round" opacity="0.75" />
          <path d="M 262 532 L 302 576" stroke="#5c4732" strokeWidth={5} strokeLinecap="round" opacity="0.7" />
        </g>

        {/* === 랜드마크 2: 좌상단 출구 돌계단 (1,1)-(2,1) === */}
        <g>
          <rect x={100} y={100} width={200} height={195} fill="url(#fb-exit-glow)" />
          {/* 고대 돌계단 */}
          {[0, 1, 2, 3, 4].map((step) => (
            <g key={`stair-${step}`}>
              <rect
                x={124 + step * 3}
                y={114 + step * 24}
                width={152 - step * 6}
                height={18}
                rx={3}
                fill={step % 2 === 0 ? "#4b4742" : "#3f3b37"}
                stroke="#231f1c"
                strokeWidth={2}
              />
              <line
                x1={128 + step * 3}
                y1={117 + step * 24}
                x2={272 - step * 3}
                y2={117 + step * 24}
                stroke="#a8a29e"
                strokeOpacity="0.28"
                strokeWidth={2}
              />
            </g>
          ))}
          {/* 출구 화살표 룬 */}
          <path
            d="M 200 120 L 218 142 L 207 142 L 207 162 L 193 162 L 193 142 L 182 142 Z"
            fill="#fbbf24"
            opacity="0.88"
          />
        </g>

        {/* === 랜드마크 3: 상단 불구덩이 8A (Fire Pit around 6.8, 1.7) === */}
        <g>
          {/* 따뜻한 불빛 확산 */}
          <circle cx={685} cy={175} r={195} fill="url(#fb-fire-glow)" />
          {/* 탄 자국 */}
          <circle cx={685} cy={175} r={54} fill="#1c1410" opacity="0.85" />
          {/* 장작 */}
          <line x1={655} y1={155} x2={715} y2={195} stroke="#3b2214" strokeWidth={12} strokeLinecap="round" />
          <line x1={715} y1={155} x2={655} y2={195} stroke="#4a2a18" strokeWidth={12} strokeLinecap="round" />
          {/* 불구덩이 돌 테두리 */}
          {[0, 36, 72, 108, 144, 180, 216, 252, 288, 324].map((deg) => {
            const rad = (deg * Math.PI) / 180;
            const rx = 685 + Math.cos(rad) * 46;
            const ry = 175 + Math.sin(rad) * 44;
            return (
              <ellipse
                key={`pit-stone-${deg}`}
                cx={rx}
                cy={ry}
                rx={12}
                ry={9}
                fill="#57534e"
                stroke="#1c1917"
                strokeWidth={2.5}
              />
            );
          })}
          {/* 불꽃 코어 */}
          <circle cx={685} cy={175} r={24} fill="#ea580c" opacity="0.88" />
          <circle cx={685} cy={173} r={14} fill="#facc15" opacity="0.95" />
          <circle cx={688} cy={171} r={6} fill="#fef9c3" />
          {/* 나무 통 & 상자 소품 */}
          <circle cx={780} cy={195} r={19} fill="#6b4423" stroke="#291709" strokeWidth={3} />
          <circle cx={780} cy={195} r={11} fill="none" stroke="#3f2511" strokeWidth={2} />
          <rect
            x={555}
            y={128}
            width={34}
            height={28}
            rx={3}
            transform="rotate(-14 572 142)"
            fill="#5c3a1e"
            stroke="#241509"
            strokeWidth={3}
          />
        </g>

        {/* === 랜드마크 4: 중앙 교차로 바위 & 자갈 === */}
        <g fill="#57534e" stroke="#1c1917" strokeWidth={2.5} opacity="0.85">
          <ellipse cx={615} cy={520} rx={22} ry={15} />
          <ellipse cx={740} cy={510} rx={18} ry={13} />
          <ellipse cx={725} cy={635} rx={20} ry={14} />
          <ellipse cx={610} cy={630} rx={15} ry={11} />
          <circle cx={650} cy={540} r={8} fill="#78716c" />
          <circle cx={712} cy={548} r={7} fill="#78716c" />
        </g>

        {/* === 랜드마크 5: 우측 야생 정원 26A (x 9..12, y 4..7) === */}
        <g>
          {/* 울창한 풀숲 & 덩굴 */}
          {[
            [1020, 470, 34],
            [1140, 465, 38],
            [1060, 690, 36],
            [1155, 705, 32],
            [1230, 560, 28],
            [970, 620, 26],
          ].map(([fx, fy, fr], i) => (
            <g key={`fern-${i}`}>
              <circle cx={fx} cy={fy} r={fr} fill="#2d4c1e" opacity="0.82" />
              <circle cx={fx - 6} cy={fy - 5} r={fr * 0.65} fill="#3f6212" opacity="0.7" />
            </g>
          ))}
          {/* 야생화 꽃송이 (붉은빛/금빛 포인트) */}
          {[
            [1055, 575, "#e11d48"],
            [1078, 595, "#f43f5e"],
            [1045, 608, "#fb7185"],
            [1125, 520, "#f59e0b"],
            [1148, 540, "#fbbf24"],
            [1105, 665, "#f43f5e"],
          ].map(([bx, by, col], i) => (
            <g key={`blossom-${i}`}>
              <circle cx={bx as number} cy={by as number} r={9} fill={col as string} opacity="0.88" />
              <circle cx={bx as number} cy={by as number} r={3.5} fill="#fef08a" />
            </g>
          ))}
        </g>

        {/* === 랜드마크 6: 하단 매복로 9A & 우하단 입구 === */}
        <g>
          {/* 입구 빛 & 화살표 */}
          <rect x={900} y={900} width={200} height={200} fill="url(#fb-entrance-glow)" />
          <path
            d="M 1030 1000 L 1054 982 L 1054 993 L 1076 993 L 1076 1007 L 1054 1007 L 1054 1018 Z"
            fill="#34d399"
            opacity="0.82"
          />
          {/* 부서진 나무 마차 잔해 (9A 하단 분위기 소품) */}
          <g transform="translate(650, 1085) rotate(-6)" opacity="0.78">
            <rect x={-70} y={-24} width={140} height={48} rx={5} fill="#4d321c" stroke="#1e1208" strokeWidth={3} />
            <line x1={-66} y1={-8} x2={66} y2={-8} stroke="#2a1a0e" strokeWidth={2.5} />
            <line x1={-66} y1={8} x2={66} y2={8} stroke="#2a1a0e" strokeWidth={2.5} />
            <circle cx={42} cy={-30} r={18} fill="none" stroke="#5c3d22" strokeWidth={5} />
            <circle cx={42} cy={-30} r={5} fill="#3b2412" />
          </g>
        </g>

        {/* 전체 회화적 흙/종이 질감 오버레이 */}
        <rect x={0} y={0} width={vbW} height={vbH} filter="url(#fb-earth-grain)" opacity="0.55" />

        {/* 은은한 양피지 격자선 (선택 시) */}
        {showGrid && (
          <g stroke="#f5e6c8" strokeOpacity="0.14" strokeWidth={1.5}>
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

        {/* 구역 이름 양피지 각인 (은은하게) */}
        <g
          fontFamily="sans-serif"
          fontWeight="800"
          fontSize="26"
          letterSpacing="3"
          textAnchor="middle"
          fill="#fef3c7"
          fillOpacity="0.28"
        >
          <text x={685} y={76}>불구덩이</text>
          <text x={1095} y={456}>야생 정원</text>
          <text x={200} y={248}>탈출구</text>
          <text x={995} y={945}>입구</text>
        </g>
      </g>

      {/* 2) 두꺼운 다크스톤 외곽 경계선 + 내부 황금 림 */}
      <g strokeLinecap="square">
        {outerSegments.map(([x1, y1, x2, y2], idx) => (
          <line
            key={`wall-outer-${idx}`}
            x1={x1}
            y1={y1}
            x2={x2}
            y2={y2}
            stroke="#0c0a09"
            strokeWidth={10}
          />
        ))}
        {outerSegments.map(([x1, y1, x2, y2], idx) => (
          <line
            key={`wall-inner-${idx}`}
            x1={x1}
            y1={y1}
            x2={x2}
            y2={y2}
            stroke="#d6b47c"
            strokeOpacity="0.42"
            strokeWidth={2.5}
          />
        ))}
      </g>
    </svg>
  );
};
