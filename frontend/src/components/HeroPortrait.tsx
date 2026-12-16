import React, { useState } from "react";
import { heroNameFromId } from "../lib/gameHelpers";

interface HeroPortraitProps {
  heroId: string;
  className?: string;
}

const PAINTED_PORTRAITS = new Set<string>([
  "grisban_the_thirsty",
  "syndrael",
  "jain_fairwood",
  "tomble_burrowell",
  "avric_albright",
  "ashrian",
  "widow_tarha",
  "leoric_of_the_book",
]);

/**
 * 8명 영웅 초상화:
 * - /assets/heroes/{heroId}.jpg 회화풍 초상화가 있으면 자동 표시
 * - 없으면 오리지널 2D SVG 일러스트로 자동 폴백
 */
export const HeroPortrait: React.FC<HeroPortraitProps> = ({
  heroId,
  className = "w-28 h-28",
}) => {
  const [failedId, setFailedId] = useState<string | null>(null);

  if (PAINTED_PORTRAITS.has(heroId) && failedId !== heroId) {
    return (
      <div
        className={`${className} rounded-full overflow-hidden border-2 border-amber-400/75 shadow-2xl bg-stone-950`}
      >
        <img
          key={heroId}
          src={`/assets/heroes/${heroId}.jpg`}
          alt={heroNameFromId(heroId)}
          draggable={false}
          onError={() => setFailedId(heroId)}
          className="w-full h-full object-cover"
        />
      </div>
    );
  }

  return (
    <svg viewBox="0 0 160 160" className={className} aria-hidden="true">
      <defs>
        <clipPath id={`hp-clip-${heroId}`}>
          <circle cx={80} cy={80} r={74} />
        </clipPath>
        <radialGradient id={`hp-bg-${heroId}`} cx="50%" cy="35%" r="65%">
          <stop
            offset="0%"
            stopColor={
              heroId === "grisban_the_thirsty" || heroId === "syndrael"
                ? "#7f1d1d"
                : heroId === "jain_fairwood" || heroId === "tomble_burrowell"
                  ? "#065f46"
                  : heroId === "avric_albright" || heroId === "ashrian"
                    ? "#312e81"
                    : "#78350f"
            }
          />
          <stop offset="100%" stopColor="#0c0a09" />
        </radialGradient>
      </defs>

      <g clipPath={`url(#hp-clip-${heroId})`}>
        <rect x={0} y={0} width={160} height={160} fill={`url(#hp-bg-${heroId})`} />

        {/* 1. 굶주린 그리스반 — 붉은 수염 드워프 광전사 + 뿔 투구 + 전투도끼 */}
        {heroId === "grisban_the_thirsty" && (
          <g>
            {/* 등 뒤 전투도끼 날 */}
            <path d="M 116 32 C 138 38, 146 62, 134 86 L 114 70 Z" fill="#94a3b8" stroke="#1e293b" strokeWidth={2.5} />
            <line x1={120} y1={24} x2={98} y2={145} stroke="#5c3a21" strokeWidth={7} strokeLinecap="round" />
            {/* 어깨 갑옷 & 모피 */}
            <path d="M 24 160 C 28 118, 52 108, 80 108 C 108 108, 132 118, 136 160 Z" fill="#57534e" stroke="#1c1917" strokeWidth={3} />
            <path d="M 32 124 Q 52 108 80 116 Q 108 108 128 124 L 122 138 Q 80 128 38 138 Z" fill="#7c2d12" />
            {/* 뿔 달린 철 투구 */}
            <path d="M 46 66 C 46 38, 114 38, 114 66 Z" fill="#64748b" stroke="#0f172a" strokeWidth={3} />
            <path d="M 48 56 C 28 48, 22 30, 32 20 C 34 34, 42 42, 54 46 Z" fill="#e7e5e4" stroke="#292524" strokeWidth={2} />
            <path d="M 112 56 C 132 48, 138 30, 128 20 C 126 34, 118 42, 106 46 Z" fill="#e7e5e4" stroke="#292524" strokeWidth={2} />
            {/* 얼굴 */}
            <ellipse cx={80} cy={80} rx={28} ry={26} fill="#e8b896" stroke="#451a03" strokeWidth={2} />
            {/* 눈 & 짙은 눈썹 */}
            <path d="M 60 72 L 73 75" stroke="#7c2d12" strokeWidth={4} strokeLinecap="round" />
            <path d="M 100 72 L 87 75" stroke="#7c2d12" strokeWidth={4} strokeLinecap="round" />
            <circle cx={68} cy={79} r={3.2} fill="#1c1917" />
            <circle cx={92} cy={79} r={3.2} fill="#1c1917" />
            {/* 풍성한 붉은 드워프 수염 */}
            <path d="M 50 86 C 48 118, 62 138, 80 142 C 98 138, 112 118, 110 86 C 98 95, 62 95, 50 86 Z" fill="#b45309" stroke="#451a03" strokeWidth={2.5} />
            <path d="M 62 94 Q 80 86 98 94 Q 90 104 80 102 Q 70 104 62 94 Z" fill="#c2410c" />
          </g>
        )}

        {/* 2. 신드라엘 — 은발 여기사 + 판금 갑옷 + 수호의 검 */}
        {heroId === "syndrael" && (
          <g>
            {/* 등 뒤 대검 */}
            <rect x={112} y={24} width={9} height={110} rx={3} fill="#cbd5e1" stroke="#334155" strokeWidth={2} />
            <rect x={101} y={48} width={31} height={7} rx={2} fill="#d97706" />
            {/* 망토 & 판금 어깨 */}
            <path d="M 24 160 C 28 114, 54 106, 80 106 C 106 106, 132 114, 136 160 Z" fill="#991b1b" />
            <path d="M 32 160 C 36 122, 56 112, 80 112 C 104 112, 124 122, 128 160 Z" fill="#94a3b8" stroke="#1e293b" strokeWidth={2.5} />
            <path d="M 64 116 L 80 144 L 96 116" fill="none" stroke="#fbbf24" strokeWidth={3} />
            {/* 풍성한 은빛 머리카락 */}
            <path d="M 42 74 C 40 34, 120 34, 118 74 L 122 118 L 38 118 Z" fill="#e2e8f0" stroke="#475569" strokeWidth={2} />
            {/* 얼굴 */}
            <ellipse cx={80} cy={78} rx={24} ry={27} fill="#f5d0b5" stroke="#78350f" strokeWidth={1.8} />
            {/* 앞머리 & 써클릿 */}
            <path d="M 56 64 Q 80 54 104 64" fill="none" stroke="#fbbf24" strokeWidth={3.5} />
            <circle cx={80} cy={59} r={4} fill="#f43f5e" />
            <path d="M 55 72 Q 66 56 80 62 Q 94 56 105 72 C 102 52, 58 52, 55 72 Z" fill="#cbd5e1" />
            {/* 눈 & 입 */}
            <circle cx={70} cy={79} r={3} fill="#1e293b" />
            <circle cx={90} cy={79} r={3} fill="#1e293b" />
            <path d="M 74 93 Q 80 96 86 93" fill="none" stroke="#9f1239" strokeWidth={2} strokeLinecap="round" />
          </g>
        )}

        {/* 3. 제인 페어우드 — 초록 후드 숲의 여궁수 + 장궁 */}
        {heroId === "jain_fairwood" && (
          <g>
            {/* 등 뒤 장궁 & 화살통 */}
            <path d="M 118 24 C 142 58, 142 104, 118 142" fill="none" stroke="#92400e" strokeWidth={6} strokeLinecap="round" />
            <line x1={118} y1={26} x2={118} y2={140} stroke="#e7e5e4" strokeWidth={1.5} opacity="0.7" />
            {/* 초록 가죽 망토 */}
            <path d="M 22 160 C 28 112, 52 104, 80 104 C 108 104, 132 112, 138 160 Z" fill="#166534" stroke="#052e16" strokeWidth={2.5} />
            <path d="M 56 112 L 80 142 L 104 112" fill="#78350f" />
            {/* 후드 */}
            <path d="M 38 104 C 36 46, 56 28, 80 28 C 104 28, 124 46, 122 104 Z" fill="#15803d" stroke="#052e16" strokeWidth={3} />
            <ellipse cx={80} cy={78} rx={28} ry={31} fill="#052e16" />
            {/* 적갈색 머리카락 & 얼굴 */}
            <path d="M 56 64 C 54 88, 60 104, 66 106 L 94 106 C 100 104, 106 88, 104 64 Z" fill="#9a3412" />
            <ellipse cx={80} cy={80} rx={22} ry={25} fill="#f3c6a5" />
            <path d="M 58 72 Q 74 56 102 70 C 98 52, 62 52, 58 72 Z" fill="#b45309" />
            {/* 날카로운 에메랄드 눈 */}
            <circle cx={70} cy={80} r={3.2} fill="#065f46" />
            <circle cx={90} cy={80} r={3.2} fill="#065f46" />
            <path d="M 74 93 Q 80 96 86 93" fill="none" stroke="#9a3412" strokeWidth={2} strokeLinecap="round" />
          </g>
        )}

        {/* 4. 톰블 버로웰 — 그림자 하플링 도적 + 복면/스카프 + 쌍단검 */}
        {heroId === "tomble_burrowell" && (
          <g>
            {/* 쌍단검 실루엣 */}
            <path d="M 34 42 L 54 86 L 44 90 L 28 52 Z" fill="#cbd5e1" stroke="#334155" strokeWidth={2} />
            <path d="M 126 42 L 106 86 L 116 90 L 132 52 Z" fill="#cbd5e1" stroke="#334155" strokeWidth={2} />
            {/* 어두운 가죽 조끼 */}
            <path d="M 28 160 C 32 118, 54 110, 80 110 C 106 110, 128 118, 132 160 Z" fill="#1e293b" stroke="#0f172a" strokeWidth={2.5} />
            {/* 어두운 두건 & 뾰족한 귀 */}
            <polygon points="48,78 36,72 48,88" fill="#e8b896" />
            <polygon points="112,78 124,72 112,88" fill="#e8b896" />
            <ellipse cx={80} cy={80} rx={24} ry={25} fill="#e8b896" />
            <path d="M 54 72 C 54 44, 106 44, 106 72 C 94 62, 66 62, 54 72 Z" fill="#14532d" stroke="#052e16" strokeWidth={2.5} />
            {/* 장난기 있는 눈 & 미소 */}
            <circle cx={70} cy={79} r={3.2} fill="#0f172a" />
            <circle cx={90} cy={79} r={3.2} fill="#0f172a" />
            <path d="M 72 93 Q 82 99 91 91" fill="none" stroke="#78350f" strokeWidth={2.2} strokeLinecap="round" />
            {/* 목 스카프 */}
            <path d="M 52 104 Q 80 118 108 104 L 112 122 Q 80 132 48 122 Z" fill="#065f46" stroke="#052e16" strokeWidth={2} />
          </g>
        )}

        {/* 5. 아브릭 올브라이트 — 빛의 성직자 + 강철 견갑 + 태양 성표 */}
        {heroId === "avric_albright" && (
          <g>
            {/* 뒤쪽 성스러운 후광 */}
            <circle cx={80} cy={72} r={48} fill="none" stroke="#fbbf24" strokeOpacity="0.35" strokeWidth={3} strokeDasharray="6 5" />
            {/* 사제 갑옷 & 파란 망토 */}
            <path d="M 22 160 C 26 114, 52 106, 80 106 C 108 106, 134 114, 138 160 Z" fill="#1e3a8a" stroke="#172554" strokeWidth={2.5} />
            <path d="M 38 160 L 46 112 L 114 112 L 122 160 Z" fill="#cbd5e1" stroke="#334155" strokeWidth={2} />
            {/* 가슴 황금 태양 성표 */}
            <circle cx={80} cy={134} r={11} fill="#fbbf24" stroke="#78350f" strokeWidth={2} />
            <circle cx={80} cy={134} r={5} fill="#fef3c7" />
            {/* 짧은 흑갈색 머리 & 단정한 얼굴 */}
            <path d="M 52 74 C 50 40, 110 40, 108 74 Z" fill="#292524" />
            <ellipse cx={80} cy={80} rx={24} ry={26} fill="#e8b896" stroke="#78350f" strokeWidth={1.8} />
            <path d="M 56 66 Q 74 52 104 66 C 100 46, 60 46, 56 66 Z" fill="#292524" />
            <circle cx={70} cy={79} r={3.2} fill="#1e293b" />
            <circle cx={90} cy={79} r={3.2} fill="#1e293b" />
            <path d="M 73 94 Q 80 96 87 94" fill="none" stroke="#78350f" strokeWidth={2} strokeLinecap="round" />
          </g>
        )}

        {/* 6. 애쉬리안 — 영혼술사 + 은백 장발 + 푸른 영혼 불빛 */}
        {heroId === "ashrian" && (
          <g>
            {/* 떠다니는 영혼 불빛 */}
            <circle cx={34} cy={52} r={8} fill="#38bdf8" opacity="0.55" />
            <circle cx={128} cy={60} r={6} fill="#818cf8" opacity="0.6" />
            {/* 푸른 숄 */}
            <path d="M 24 160 C 30 116, 54 108, 80 108 C 106 108, 130 116, 136 160 Z" fill="#3730a3" stroke="#1e1b4b" strokeWidth={2.5} />
            {/* 긴 은백 머리카락 */}
            <path d="M 40 76 C 38 34, 122 34, 120 76 L 126 126 L 34 126 Z" fill="#e0f2fe" stroke="#64748b" strokeWidth={2} />
            {/* 얼굴 & 이마 영혼 문양 */}
            <ellipse cx={80} cy={80} rx={23} ry={26} fill="#f5d7c4" />
            <polygon points="80,62 84,69 80,74 76,69" fill="#38bdf8" />
            {/* 빛나는 푸른 눈 */}
            <circle cx={70} cy={81} r={3.2} fill="#0284c7" />
            <circle cx={90} cy={81} r={3.2} fill="#0284c7" />
            <path d="M 74 94 Q 80 97 86 94" fill="none" stroke="#9d174d" strokeWidth={1.8} strokeLinecap="round" />
          </g>
        )}

        {/* 7. 과부 타르하 — 어둠의 강령술사 + 금테 두건 + 호박빛 눈 */}
        {heroId === "widow_tarha" && (
          <g>
            {/* 어둠의 불꽃 */}
            <circle cx={36} cy={56} r={9} fill="#f59e0b" opacity="0.45" />
            <circle cx={124} cy={48} r={7} fill="#a855f7" opacity="0.5" />
            {/* 검은 로브 & 금테 */}
            <path d="M 20 160 C 26 112, 52 104, 80 104 C 108 104, 134 112, 140 160 Z" fill="#1c1917" stroke="#d97706" strokeWidth={2.5} />
            {/* 깊은 마법사 후드 */}
            <path d="M 36 108 C 34 42, 56 24, 80 24 C 104 24, 126 42, 124 108 Z" fill="#292524" stroke="#d97706" strokeWidth={2.8} />
            <ellipse cx={80} cy={80} rx={27} ry={30} fill="#0c0a09" />
            {/* 창백한 얼굴 & 빛나는 호박빛 눈 */}
            <ellipse cx={80} cy={82} rx={20} ry={23} fill="#e7d9cf" />
            <circle cx={71} cy={80} r={3.5} fill="#f59e0b" />
            <circle cx={89} cy={80} r={3.5} fill="#f59e0b" />
            <path d="M 73 94 Q 80 92 87 94" fill="none" stroke="#581c87" strokeWidth={2} strokeLinecap="round" />
          </g>
        )}

        {/* 8. 책의 레오릭 — 고대 룬 현자 + 흰 수염 + 황금 룬 문양 */}
        {heroId === "leoric_of_the_book" && (
          <g>
            {/* 떠다니는 황금 룬 원 */}
            <circle cx={124} cy={54} r={14} fill="none" stroke="#fbbf24" strokeWidth={2} opacity="0.7" />
            <circle cx={124} cy={54} r={5} fill="#fde047" opacity="0.85" />
            {/* 금장 학자 로브 */}
            <path d="M 22 160 C 28 114, 52 106, 80 106 C 108 106, 132 114, 138 160 Z" fill="#78350f" stroke="#fbbf24" strokeWidth={2.5} />
            <path d="M 66 108 L 80 156 L 94 108" fill="#fef3c7" opacity="0.2" />
            {/* 학자 후드/모자 */}
            <path d="M 42 78 C 40 36, 120 36, 118 78 Z" fill="#92400e" stroke="#fbbf24" strokeWidth={2.2} />
            {/* 얼굴 & 현자 수염 */}
            <ellipse cx={80} cy={78} rx={23} ry={25} fill="#ecc3a0" />
            <circle cx={71} cy={76} r={3} fill="#1c1917" />
            <circle cx={89} cy={76} r={3} fill="#1c1917" />
            {/* 단정한 흰 수염 */}
            <path d="M 56 88 C 56 116, 68 134, 80 138 C 92 134, 104 116, 104 88 C 94 96, 66 96, 56 88 Z" fill="#e7e5e4" stroke="#78716c" strokeWidth={2} />
          </g>
        )}
      </g>

      {/* 외곽 엔틱 골드 메달 링 */}
      <circle
        cx={80}
        cy={80}
        r={74}
        fill="none"
        stroke="#e2b872"
        strokeOpacity="0.65"
        strokeWidth={3.5}
      />
    </svg>
  );
};
