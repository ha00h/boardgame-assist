import React, { useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  Compass,
  Crown,
  Flame,
  Lock,
  Maximize2,
  Minus,
  Plus,
  RotateCcw,
  Shield,
  Sparkles,
} from "lucide-react";

export type QuestAct = "intro" | "act1" | "act2" | "interlude" | "finale";

export interface CampaignNode {
  id: string;
  act: QuestAct;
  actLabel: string;
  titleKo: string;
  titleEn: string;
  /** SVG 1000x720 기준 좌표 */
  x: number;
  y: number;
  description: string;
  playableInMvp?: boolean;
  /** 1막 퀘스트의 승패 분기 (2막 연결) */
  heroWinNext?: string;
  overlordWinNext?: string;
  /** 선행 퀘스트 ID */
  parentId?: string;
  branchCondition?: "heroes" | "overlord";
}

const ARHYNN_POS = { x: 365, y: 205 };
const MAP_W = 1000;
const MAP_H = 680;
const DEFAULT_ZOOM = 1.6;
const DEFAULT_CENTER = { x: 405, y: 225 }; // 아린(Arhynn)과 1막 5곳 중심

function clampCamera(cx: number, cy: number, zoom: number, aspectRatio: number) {
  const z = Math.max(1, Math.min(2.6, zoom));
  if (z <= 1.01) {
    return { zoom: 1, cx: MAP_W / 2, cy: MAP_H / 2, vw: MAP_W, vh: MAP_H };
  }
  const vw = MAP_W / z;
  // 실제 컨테이너 비율에 맞춘 가시 높이(vh)로 클램프해야 상하 끝까지 이동 가능
  const vh = Math.min(MAP_H, vw / Math.max(0.5, aspectRatio));
  const minX = vw / 2;
  const maxX = MAP_W - vw / 2;
  const minY = vh / 2;
  const maxY = MAP_H - vh / 2;
  return {
    zoom: z,
    cx: Math.max(minX, Math.min(maxX, cx)),
    cy: Math.max(minY, Math.min(maxY, cy)),
    vw,
    vh,
  };
}

export const CAMPAIGN_NODES: CampaignNode[] = [
  // Act I (5개 — 아린(Arhynn)에서 출발해 영웅이 선택)
  {
    id: "fat_goblin",
    act: "act1",
    actLabel: "1막",
    titleKo: "뚱뚱한 고블린",
    titleEn: "A Fat Goblin",
    x: 418,
    y: 72,
    description: "납치된 마을 사람들을 구하기 위해 고블린 부관 스플리그의 은신처로 향한다.",
    heroWinNext: "monsters_hoard",
    overlordWinNext: "frozen_spire",
  },
  {
    id: "castle_daerion",
    act: "act1",
    actLabel: "1막",
    titleKo: "다에리온 성",
    titleEn: "Castle Daerion",
    x: 95,
    y: 292,
    description: "포위된 다에리온 성채를 지키고 침공군을 물리쳐야 한다.",
    parentId: "first_blood",
    heroWinNext: "dawnblade",
    overlordWinNext: "desecrated_tomb",
  },
  {
    id: "cardinals_plight",
    act: "act1",
    actLabel: "1막",
    titleKo: "추기경의 위기",
    titleEn: "The Cardinal's Plight",
    x: 695,
    y: 252,
    description: "어둠에 물든 대성당에서 추기경과 성유물을 지켜내라.",
    parentId: "first_blood",
    heroWinNext: "enduring_elements",
    overlordWinNext: "ritual_of_shadows",
  },
  {
    id: "masquerade_ball",
    act: "act1",
    actLabel: "1막",
    titleKo: "가면무도회",
    titleEn: "The Masquerade Ball",
    x: 562,
    y: 84,
    description: "귀족 저택의 가면무도회에 잠입한 그림자 세력을 색출한다.",
    parentId: "first_blood",
    heroWinNext: "blood_of_heroes",
    overlordWinNext: "twin_idols",
  },
  {
    id: "death_on_the_wing",
    act: "act1",
    actLabel: "1막",
    titleKo: "날개 위의 죽음",
    titleEn: "Death on the Wing",
    x: 315,
    y: 358,
    description: "강 너머 요새를 습격한 괴조와 그림자 군세를 저지한다.",
    parentId: "first_blood",
    heroWinNext: "wyrm_turns",
    overlordWinNext: "wyrm_rises",
  },

  // Act II (각 1막의 영웅 승 / 군주 승 분기)
  {
    id: "monsters_hoard",
    act: "act2",
    actLabel: "2막 · 영웅 분기",
    titleKo: "괴물의 보물창고",
    titleEn: "The Monster's Hoard",
    x: 535,
    y: 595,
    description: "‘뚱뚱한 고블린’ 영웅 승리 시 해금되는 2막 여정.",
    parentId: "fat_goblin",
    branchCondition: "heroes",
  },
  {
    id: "frozen_spire",
    act: "act2",
    actLabel: "2막 · 군주 분기",
    titleKo: "얼어붙은 첨탑",
    titleEn: "The Frozen Spire",
    x: 205,
    y: 535,
    description: "‘뚱뚱한 고블린’ 군주 승리 시 해금되는 2막 여정.",
    parentId: "fat_goblin",
    branchCondition: "overlord",
  },
  {
    id: "dawnblade",
    act: "act2",
    actLabel: "2막 · 영웅 분기",
    titleKo: "여명의 검",
    titleEn: "The Dawnblade",
    x: 222,
    y: 165,
    description: "‘다에리온 성’ 영웅 승리 시 해금되는 2막 여정.",
    parentId: "castle_daerion",
    branchCondition: "heroes",
  },
  {
    id: "desecrated_tomb",
    act: "act2",
    actLabel: "2막 · 군주 분기",
    titleKo: "더럽혀진 무덤",
    titleEn: "The Desecrated Tomb",
    x: 682,
    y: 105,
    description: "‘다에리온 성’ 군주 승리 시 해금되는 2막 여정.",
    parentId: "castle_daerion",
    branchCondition: "overlord",
  },
  {
    id: "enduring_elements",
    act: "act2",
    actLabel: "2막 · 영웅 분기",
    titleKo: "원소의 시련",
    titleEn: "Enduring the Elements",
    x: 682,
    y: 540,
    description: "‘추기경의 위기’ 영웅 승리 시 해금되는 2막 여정.",
    parentId: "cardinals_plight",
    branchCondition: "heroes",
  },
  {
    id: "ritual_of_shadows",
    act: "act2",
    actLabel: "2막 · 군주 분기",
    titleKo: "그림자 의식",
    titleEn: "The Ritual of Shadows",
    x: 892,
    y: 382,
    description: "‘추기경의 위기’ 군주 승리 시 해금되는 2막 여정.",
    parentId: "cardinals_plight",
    branchCondition: "overlord",
  },
  {
    id: "blood_of_heroes",
    act: "act2",
    actLabel: "2막 · 영웅 분기",
    titleKo: "영웅의 피",
    titleEn: "Blood of Heroes",
    x: 752,
    y: 452,
    description: "‘가면무도회’ 영웅 승리 시 해금되는 2막 여정.",
    parentId: "masquerade_ball",
    branchCondition: "heroes",
  },
  {
    id: "twin_idols",
    act: "act2",
    actLabel: "2막 · 군주 분기",
    titleKo: "쌍둥이 우상",
    titleEn: "The Twin Idols",
    x: 878,
    y: 580,
    description: "‘가면무도회’ 군주 승리 시 해금되는 2막 여정.",
    parentId: "masquerade_ball",
    branchCondition: "overlord",
  },
  {
    id: "wyrm_turns",
    act: "act2",
    actLabel: "2막 · 영웅 분기",
    titleKo: "고룡의 변심",
    titleEn: "The Wyrm Turns",
    x: 838,
    y: 92,
    description: "‘날개 위의 죽음’ 영웅 승리 시 해금되는 2막 여정.",
    parentId: "death_on_the_wing",
    branchCondition: "heroes",
  },
  {
    id: "wyrm_rises",
    act: "act2",
    actLabel: "2막 · 군주 분기",
    titleKo: "깨어난 고룡",
    titleEn: "The Wyrm Rises",
    x: 902,
    y: 192,
    description: "‘날개 위의 죽음’ 군주 승리 시 해금되는 2막 여정.",
    parentId: "death_on_the_wing",
    branchCondition: "overlord",
  },

  // Interlude & Finale
  {
    id: "interlude",
    act: "interlude",
    actLabel: "막간 (Interlude)",
    titleKo: "막간 여정",
    titleEn: "Interlude",
    x: 118,
    y: 86,
    description: "1막 3개 퀘스트 완료 후 우세 진영에 따라 막간 퀘스트가 결정된다.",
  },
  {
    id: "finale",
    act: "finale",
    actLabel: "최종장 (Finale)",
    titleKo: "최종 결전",
    titleEn: "Finale",
    x: 592,
    y: 365,
    description: "2막 완료 후 캠페인의 운명을 가르는 최종 결전.",
  },
];

// 지도의 여행 경로 (아린 성채에서 1막 5곳으로 뻗어나가는 점선 도로)
const ARHYNN_ACT1_ROUTES = [
  "fat_goblin",
  "masquerade_ball",
  "castle_daerion",
  "death_on_the_wing",
  "cardinals_plight",
  "finale",
];

const MAP_ROUTES: Array<[string, string]> = [
  ["castle_daerion", "interlude"],
  ["castle_daerion", "dawnblade"],
  ["death_on_the_wing", "frozen_spire"],
  ["frozen_spire", "monsters_hoard"],
  ["monsters_hoard", "enduring_elements"],
  ["enduring_elements", "blood_of_heroes"],
  ["blood_of_heroes", "twin_idols"],
  ["blood_of_heroes", "ritual_of_shadows"],
  ["cardinals_plight", "desecrated_tomb"],
  ["cardinals_plight", "wyrm_turns"],
  ["cardinals_plight", "wyrm_rises"],
  ["cardinals_plight", "ritual_of_shadows"],
  ["cardinals_plight", "finale"],
  ["enduring_elements", "finale"],
];

interface CampaignMapProps {
  selectedQuestId: string;
  onSelectQuest: (questId: string) => void;
  onStartPrologue?: () => void;
  partyCount?: number;
  busy?: boolean;
}

export const CampaignMap: React.FC<CampaignMapProps> = ({
  selectedQuestId,
  onSelectQuest,
  onStartPrologue,
  partyCount = 3,
  busy = false,
}) => {
  const [inspectId, setInspectId] = useState<string>("fat_goblin");
  // false = 프롤로그(첫 피) 플로팅 창 표시 / true = 1막 대륙 지도 탐색
  const [simClearedIntro, setSimClearedIntro] = useState(false);
  const [mapImgFailed, setMapImgFailed] = useState(false);

  // 컨테이너 실제 가로/세로 비율 추적 (상하좌우 끝까지 정확히 이동)
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [aspect, setAspect] = useState(2.2);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const update = () => {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) {
        setAspect(r.width / r.height);
      }
    };
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // 아린 중심 기본 줌 카메라 상태 + 드래그 이동
  const [cam, setCam] = useState(() =>
    clampCamera(DEFAULT_CENTER.x, DEFAULT_CENTER.y, DEFAULT_ZOOM, 2.2)
  );
  const [dragging, setDragging] = useState(false);
  const svgRef = useRef<SVGSVGElement | null>(null);
  const dragRef = useRef<{
    startX: number;
    startY: number;
    startCx: number;
    startCy: number;
    moved: boolean;
  } | null>(null);

  const clamped = clampCamera(cam.cx, cam.cy, cam.zoom, aspect);
  const vw = clamped.vw;
  const vh = clamped.vh;
  const vx = clamped.cx - vw / 2;
  const vy = clamped.cy - vh / 2;

  const zoomBy = (delta: number) => {
    setCam((prev) => clampCamera(prev.cx, prev.cy, prev.zoom + delta, aspect));
  };

  const resetToArhynn = () => {
    setCam(clampCamera(DEFAULT_CENTER.x, DEFAULT_CENTER.y, DEFAULT_ZOOM, aspect));
  };

  const fitWholeMap = () => {
    setCam(clampCamera(MAP_W / 2, MAP_H / 2, 1, aspect));
  };

  const handlePointerDown = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!simClearedIntro) return;
    dragRef.current = {
      startX: e.clientX,
      startY: e.clientY,
      startCx: clamped.cx,
      startCy: clamped.cy,
      moved: false,
    };
    setDragging(true);
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const d = dragRef.current;
    const svg = svgRef.current;
    if (!d || !svg) return;
    const dx = e.clientX - d.startX;
    const dy = e.clientY - d.startY;
    if (Math.hypot(dx, dy) > 4) d.moved = true;
    const rect = svg.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const scaleX = vw / rect.width;
    const scaleY = vh / rect.height;
    setCam((prev) =>
      clampCamera(d.startCx - dx * scaleX, d.startCy - dy * scaleY, prev.zoom, aspect)
    );
  };

  const handlePointerUp = (e: React.PointerEvent<SVGSVGElement>) => {
    if (dragRef.current) {
      try {
        e.currentTarget.releasePointerCapture(e.pointerId);
      } catch {
        // ignore
      }
    }
    setDragging(false);
    setTimeout(() => {
      dragRef.current = null;
    }, 0);
  };

  const handleWheel = (e: React.WheelEvent<SVGSVGElement>) => {
    if (!simClearedIntro) return;
    e.preventDefault();
    const step = e.deltaY < 0 ? 0.2 : -0.2;
    zoomBy(step);
  };

  const nodeById = new Map(CAMPAIGN_NODES.map((n) => [n.id, n]));
  const inspected = nodeById.get(inspectId) || CAMPAIGN_NODES[0];

  const isNodeUnlocked = (n: CampaignNode): boolean => {
    if (simClearedIntro && n.act === "act1") return true;
    return false;
  };

  // 현재 선택한 노드만 하이라이트 (다음 분기 스포일러 제거)
  const highlightedIds = new Set<string>([inspected.id]);

  return (
    <div className="flex-1 min-h-0 flex flex-col gap-2.5">
      {/* 지도 상단 컨트롤 & 진행 단계 시뮬레이터 */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs shrink-0">
        <div className="flex items-center gap-2">
          <Compass className="w-4 h-4 text-amber-400" />
          <span className="font-bold text-amber-100 font-fantasy">
            그림자 룬(The Shadow Rune) 여정 지도
          </span>
        </div>

        <div className="flex items-center gap-1.5 text-[11px]">
          <button
            type="button"
            onClick={() => {
              setSimClearedIntro(false);
              setInspectId("first_blood");
            }}
            className={`px-2.5 py-1 rounded-lg border font-semibold transition ${
              !simClearedIntro
                ? "bg-amber-800/90 border-amber-400/70 text-amber-50"
                : "bg-stone-900 border-stone-700 text-stone-400 hover:text-amber-100"
            }`}
          >
            프롤로그
          </button>
          <button
            type="button"
            onClick={() => setSimClearedIntro(true)}
            className={`px-2.5 py-1 rounded-lg border font-semibold transition flex items-center gap-1 ${
              simClearedIntro
                ? "bg-emerald-900/80 border-emerald-400/70 text-emerald-100"
                : "bg-stone-900 border-stone-700 text-stone-400 hover:text-amber-100"
            }`}
          >
            <Sparkles className="w-3 h-3" /> 1막 여정 보기
          </button>
        </div>
      </div>

      {/* 오리지널 판타지 양피지 월드맵 SVG (아린 기본 줌 + 상하좌우 끝까지 드래그 이동) */}
      <div
        ref={containerRef}
        className="relative flex-1 min-h-0 w-full rounded-xl overflow-hidden border border-amber-700/50 shadow-2xl bg-[#16130e] flex items-center justify-center"
      >
        <svg
          ref={svgRef}
          viewBox={`${vx} ${vy} ${vw} ${vh}`}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onPointerCancel={handlePointerUp}
          onWheel={handleWheel}
          className={`w-full h-full block select-none touch-none ${
            simClearedIntro ? (dragging ? "cursor-grabbing" : "cursor-grab") : ""
          }`}
          preserveAspectRatio="xMidYMid meet"
        >
          <defs>
            <radialGradient id="cm-parchment" cx="50%" cy="45%" r="65%">
              <stop offset="0%" stopColor="#2f2a1f" />
              <stop offset="65%" stopColor="#211d15" />
              <stop offset="100%" stopColor="#14110c" />
            </radialGradient>
            <radialGradient id="cm-ice" cx="50%" cy="50%" r="55%">
              <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.42" />
              <stop offset="60%" stopColor="#0e7490" stopOpacity="0.18" />
              <stop offset="100%" stopColor="#0c4a6e" stopOpacity="0" />
            </radialGradient>
            <radialGradient id="cm-volcano" cx="50%" cy="50%" r="55%">
              <stop offset="0%" stopColor="#ea580c" stopOpacity="0.32" />
              <stop offset="65%" stopColor="#7c2d12" stopOpacity="0.16" />
              <stop offset="100%" stopColor="#1c1917" stopOpacity="0" />
            </radialGradient>
            <radialGradient id="cm-forest" cx="50%" cy="50%" r="55%">
              <stop offset="0%" stopColor="#365314" stopOpacity="0.42" />
              <stop offset="100%" stopColor="#1a2e05" stopOpacity="0" />
            </radialGradient>
          </defs>

          {/* 양피지 베이스 + 회화풍 대륙 지도 이미지(/assets/campaign_map.jpg 있으면 자동 표시) */}
          <rect x={0} y={0} width={1000} height={680} fill="url(#cm-parchment)" />
          {!mapImgFailed ? (
            <>
              <image
                href="/assets/campaign_map.jpg"
                x={0}
                y={0}
                width={1000}
                height={680}
                preserveAspectRatio="xMidYMid slice"
                opacity="0.88"
                onError={() => setMapImgFailed(true)}
              />
              {/* 핀과 경로 가독성을 위한 은은한 다크 비네팅 */}
              <rect x={0} y={0} width={1000} height={680} fill="#0b0907" opacity="0.28" />
            </>
          ) : (
            <>
              {/* 이미지 미존재 시 기본 SVG 대륙 지형 폴백 */}
              <ellipse cx={420} cy={170} rx={280} ry={140} fill="url(#cm-forest)" />
              <ellipse cx={230} cy={520} rx={210} ry={170} fill="url(#cm-ice)" />
              <ellipse cx={865} cy={170} rx={155} ry={130} fill="url(#cm-volcano)" />
              <ellipse cx={645} cy={495} rx={75} ry={42} fill="#0e7490" opacity="0.35" />

              <path
                d="M 20 440 C 120 350, 210 275, 340 292 C 455 305, 560 305, 650 245 C 720 205, 790 215, 860 250"
                fill="none"
                stroke="#0ea5e9"
                strokeOpacity="0.28"
                strokeWidth={24}
                strokeLinecap="round"
              />
              <path
                d="M 20 440 C 120 350, 210 275, 340 292 C 455 305, 560 305, 650 245 C 720 205, 790 215, 860 250"
                fill="none"
                stroke="#7dd3fc"
                strokeOpacity="0.25"
                strokeWidth={5}
                strokeLinecap="round"
              />

              <g fill="#2b2620" stroke="#57534e" strokeOpacity="0.35" strokeWidth={1.5}>
                <polygon points="435,390 475,315 515,390" />
                <polygon points="480,415 520,338 560,415" />
                <polygon points="185,550 245,415 305,550" fill="#1e3a4c" stroke="#7dd3fc" />
                <polygon points="785,220 845,115 915,220" fill="#291d1a" stroke="#f97316" />
              </g>
            </>
          )}

          {/* 아린(Arhynn) 중심 도시 표식 */}
          <text
            x={365}
            y={170}
            textAnchor="middle"
            fontFamily="Gowun Batang, Georgia, serif"
            fontSize="12"
            fontWeight="700"
            letterSpacing="3"
            stroke="#0c0a08"
            strokeWidth="4"
            paintOrder="stroke"
            fill="#fde68a"
          >
            ARHYNN · 아린
          </text>

          {/* 여행 점선 도로 */}
          <g fill="none">
            {/* 아린 중심 성채에서 1막 주요 거점으로 뻗는 도로 */}
            {ARHYNN_ACT1_ROUTES.map((targetId, idx) => {
              const target = nodeById.get(targetId);
              if (!target) return null;
              const isUnlockedRoute = simClearedIntro && target.act === "act1";
              return (
                <line
                  key={`arhynn-${idx}`}
                  x1={ARHYNN_POS.x}
                  y1={ARHYNN_POS.y}
                  x2={target.x}
                  y2={target.y}
                  stroke={isUnlockedRoute ? "#34d399" : "#a8a29e"}
                  strokeOpacity={isUnlockedRoute ? 0.72 : 0.28}
                  strokeWidth={isUnlockedRoute ? 2.5 : 2}
                  strokeDasharray="5 6"
                />
              );
            })}

            {MAP_ROUTES.map(([aId, bId], idx) => {
              const a = nodeById.get(aId);
              const b = nodeById.get(bId);
              if (!a || !b) return null;
              const isUnlockedRoute =
                isNodeUnlocked(a) && isNodeUnlocked(b);
              return (
                <line
                  key={`rt-${idx}`}
                  x1={a.x}
                  y1={a.y}
                  x2={b.x}
                  y2={b.y}
                  stroke={isUnlockedRoute ? "#34d399" : "#a8a29e"}
                  strokeOpacity={isUnlockedRoute ? 0.65 : 0.25}
                  strokeWidth={2}
                  strokeDasharray="5 6"
                />
              );
            })}
          </g>

          {/* 퀘스트 노드 핀 */}
          {CAMPAIGN_NODES.map((n) => {
            const unlocked = isNodeUnlocked(n);
            const isSelected = n.id === inspectId;
            const radius = n.act === "act1" ? 15 : 12;

            let fill = "#1c1917";
            let stroke = "#57534e";
            if (unlocked) {
              fill = "#065f46";
              stroke = "#6ee7b7";
            }

            return (
              <g
                key={n.id}
                onClick={() => {
                  if (dragRef.current?.moved) return;
                  setInspectId(n.id);
                  if (n.playableInMvp) onSelectQuest(n.id);
                }}
                className="cursor-pointer"
              >
                {isSelected && (
                  <circle
                    cx={n.x}
                    cy={n.y}
                    r={radius + 7}
                    fill="none"
                    stroke="#f59e0b"
                    strokeOpacity={0.9}
                    strokeWidth={2}
                  />
                )}

                <circle
                  cx={n.x}
                  cy={n.y}
                  r={radius}
                  fill={fill}
                  stroke={isSelected ? "#fef08a" : stroke}
                  strokeWidth={isSelected ? 3 : 2}
                />

                {/* 막 번호 표기 */}
                <text
                  x={n.x}
                  y={n.y + 4}
                  textAnchor="middle"
                  fontSize="9.5"
                  fontWeight="800"
                  fill={unlocked ? "#fef3c7" : "#a8a29e"}
                >
                  {n.act === "act1"
                    ? "I"
                    : n.act === "act2"
                      ? "II"
                      : n.act === "interlude"
                        ? "막간"
                        : "최종"}
                </text>

                {/* 노드 한글 이름 배지 */}
                <g transform={`translate(${n.x}, ${n.y + radius + 14})`}>
                  <rect
                    x={-54}
                    y={-11}
                    width={108}
                    height={18}
                    rx={5}
                    fill="#0c0a09"
                    fillOpacity={isSelected || unlocked ? 0.92 : 0.72}
                    stroke={isSelected ? "#fbbf24" : unlocked ? "#6ee7b7" : "#44403c"}
                    strokeWidth={1}
                  />
                  <text
                    x={0}
                    y={2}
                    textAnchor="middle"
                    fontSize="10"
                    fontWeight={isSelected || unlocked ? "700" : "500"}
                    fill={isSelected ? "#fef08a" : unlocked ? "#ecfdf5" : "#a8a29e"}
                  >
                    {n.titleKo.length > 10 ? `${n.titleKo.slice(0, 9)}…` : n.titleKo}
                  </text>
                </g>
              </g>
            );
          })}

          {/* 좌하단 지도 타이틀 배너 */}
          <g transform="translate(24, 622)">
            <rect
              x={0}
              y={0}
              width={235}
              height={36}
              rx={8}
              fill="#1c1510"
              fillOpacity="0.92"
              stroke="#b45309"
              strokeWidth={1.5}
            />
            <text
              x={118}
              y={23}
              textAnchor="middle"
              fontFamily="Gowun Batang, Cinzel, serif"
              fontSize="14"
              fontWeight="700"
              fill="#fde68a"
            >
              THE SHADOW RUNE · 그림자 룬
            </text>
          </g>
        </svg>

        {/* 우하단 확대/축소/이동 툴바 (1막 대륙 지도 탐색 시 표시) */}
        {simClearedIntro && (
          <div className="absolute bottom-2.5 right-2.5 z-10 flex items-center gap-1 bg-stone-950/90 backdrop-blur border border-amber-800/60 rounded-xl p-1 shadow-xl text-[11px]">
            <button
              type="button"
              onClick={() => zoomBy(0.3)}
              title="확대"
              className="p-1.5 rounded-lg bg-stone-900 hover:bg-stone-800 text-amber-200 transition"
            >
              <Plus className="w-3.5 h-3.5" />
            </button>
            <span className="px-1.5 font-mono text-amber-200/85 min-w-[40px] text-center">
              {Math.round(cam.zoom * 100)}%
            </span>
            <button
              type="button"
              onClick={() => zoomBy(-0.3)}
              title="축소"
              className="p-1.5 rounded-lg bg-stone-900 hover:bg-stone-800 text-amber-200 transition"
            >
              <Minus className="w-3.5 h-3.5" />
            </button>
            <div className="w-px h-4 bg-amber-900/50 mx-0.5" />
            <button
              type="button"
              onClick={resetToArhynn}
              title="아린 중심으로 복귀"
              className="px-2 py-1 rounded-lg bg-stone-900 hover:bg-stone-800 text-amber-200 font-semibold flex items-center gap-1 transition"
            >
              <RotateCcw className="w-3 h-3" /> 아린
            </button>
            <button
              type="button"
              onClick={fitWholeMap}
              title="대륙 전체 보기"
              className="px-2 py-1 rounded-lg bg-stone-900 hover:bg-stone-800 text-stone-300 hover:text-amber-100 font-semibold flex items-center gap-1 transition"
            >
              <Maximize2 className="w-3 h-3" /> 전체
            </button>
          </div>
        )}

        {/* 프롤로그(첫 피) 플로팅 윈도우 — 튜토리얼은 지도에 핀이 없으므로 지도 위 오버레이 카드로 연출 */}
        {!simClearedIntro && (
          <div className="absolute inset-0 z-20 bg-stone-950/55 backdrop-blur-[2px] flex items-center justify-center p-4">
            <div className="rpg-panel rounded-2xl max-w-md w-full p-5 sm:p-6 space-y-4 border-amber-400/60 shadow-[0_20px_60px_rgba(0,0,0,0.9)]">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="w-10 h-10 rounded-xl bg-gradient-to-b from-amber-600 to-amber-950 border border-amber-300/70 flex items-center justify-center shrink-0">
                    <Flame className="w-5 h-5 text-amber-200 torch-glow" />
                  </div>
                  <div>
                    <span className="inline-block px-2 py-0.5 rounded-full bg-amber-950 border border-amber-500/70 text-[10px] font-bold text-amber-300 tracking-wider">
                      프롤로그 · 입문 여정
                    </span>
                    <h3 className="text-xl font-bold font-fantasy text-amber-50 mt-0.5">
                      첫 피{" "}
                      <span className="text-xs font-normal text-stone-400">(First Blood)</span>
                    </h3>
                  </div>
                </div>
              </div>

              <div className="rpg-divider" />

              <p className="text-xs sm:text-sm text-stone-200 leading-relaxed">
                아린(Arhynn)으로 향하는 어둠의 숲길, 에틴 마울러와 고블린 무리가 앞길을 가로막았다.
                이 첫 번째 매복을 돌파하면 그림자 룬 대륙의 1막 여정이 열린다.
              </p>

              <div className="grid grid-cols-2 gap-2 text-[11px]">
                <div className="rounded-lg bg-emerald-950/55 border border-emerald-700/60 px-3 py-2">
                  <div className="text-emerald-300 font-bold flex items-center gap-1">
                    <Shield className="w-3 h-3" /> 영웅 승리 조건
                  </div>
                  <div className="text-amber-50 mt-0.5">에틴 마울러 처치</div>
                </div>
                <div className="rounded-lg bg-rose-950/55 border border-rose-700/60 px-3 py-2">
                  <div className="text-rose-300 font-bold flex items-center gap-1">
                    <Crown className="w-3 h-3" /> 군주 승리 조건
                  </div>
                  <div className="text-amber-50 mt-0.5">고블린 5마리 탈출</div>
                </div>
              </div>

              <div className="flex flex-col sm:flex-row items-center gap-2 pt-1">
                {onStartPrologue && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={onStartPrologue}
                    className="w-full sm:flex-1 py-2.5 px-4 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-400/70 disabled:opacity-40 font-bold text-sm text-amber-50 shadow-[0_4px_14px_rgba(217,119,6,0.35)] font-fantasy transition"
                  >
                    {busy ? "모험을 여는 중..." : `⚔️ 첫 피 모험 떠나기 (${partyCount}인)`}
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setSimClearedIntro(true)}
                  className="w-full sm:w-auto px-3.5 py-2.5 rounded-xl bg-stone-900/90 hover:bg-stone-800 border border-stone-700 text-xs font-semibold text-stone-300 hover:text-amber-100 transition"
                >
                  대륙 지도 둘러보기
                </button>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* 선택한 지점의 여정 상세 카드 (1막 지도 탐색 시 컴팩트하게 하단 고정) */}
      {simClearedIntro && (
      <div className="rounded-xl rpg-card px-3.5 py-2.5 space-y-1 text-xs shrink-0">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            {inspected.playableInMvp ? (
              <Flame className="w-4 h-4 text-amber-400" />
            ) : isNodeUnlocked(inspected) ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-400" />
            ) : (
              <Lock className="w-4 h-4 text-stone-400" />
            )}
            <span className="font-bold text-sm text-amber-100 font-fantasy">
              [{inspected.actLabel}] {inspected.titleKo}
            </span>
            <span className="text-[11px] text-stone-400">({inspected.titleEn})</span>
          </div>

          {inspected.playableInMvp ? (
            <span className="px-2.5 py-0.5 rounded-full bg-emerald-950 border border-emerald-500/70 text-[11px] font-bold text-emerald-300">
              플레이 가능 · 선택됨
            </span>
          ) : isNodeUnlocked(inspected) ? (
            <span className="px-2.5 py-0.5 rounded-full bg-amber-950 border border-amber-500/70 text-[11px] font-bold text-amber-200">
              1막 선택지 · 준비 중
            </span>
          ) : (
            <span className="px-2.5 py-0.5 rounded-full bg-stone-900 border border-stone-700 text-[11px] text-stone-400">
              봉인됨 (선행 여정 필요)
            </span>
          )}
        </div>

        <p className="text-stone-300 leading-relaxed">{inspected.description}</p>

        {/* 범례 */}
        <div className="flex flex-wrap gap-3 pt-1 text-[10px] text-stone-400 border-t border-stone-800/80">
          <span className="flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-800 border border-emerald-300 inline-block" /> 해금된 여정
          </span>
          <span className="flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-full bg-stone-900 border border-stone-600 inline-block" /> 미해금
          </span>
        </div>
      </div>
      )}
    </div>
  );
};
