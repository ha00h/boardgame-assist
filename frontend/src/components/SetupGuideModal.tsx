import React, { useState } from "react";
import { CheckCircle2, Circle, ClipboardCheck, X } from "lucide-react";

interface SetupGuideModalProps {
  heroCount: number;
  onComplete: () => void;
}

const CHECKLIST_ITEMS = [
  {
    id: "tiles",
    group: "1. 맵 타일 배치",
    text: "입구(EN) · 야생 정원(26A+E3) · 불구덩이(8A+E1) · 물(12A) · 출구(EX) 지도조각을 퀘스트북 도식대로 조립합니다.",
  },
  {
    id: "tokens",
    group: "2. 수색 토큰 배치",
    text: "지도에 표시된 수색 마커 위치(영웅 수 기준 2~4개)에 수색 토큰을 뒷면으로 놓습니다.",
  },
  {
    id: "monsters",
    group: "3. 몬스터 피규어 배치",
    text: "야생 정원에 고블린 궁수 무리(부하+두목), 불구덩이에 2×2 에틴(마울러 지정: 체력 +영웅당 2)을 놓습니다.",
  },
  {
    id: "heroes",
    group: "4. 영웅 · 카드 준비",
    text: "영웅 피규어를 입구 칸에 놓고, 어둠의 군주 기본 덱 15장·수색 덱 12장을 섞어 준비합니다.",
  },
];

export const SetupGuideModal: React.FC<SetupGuideModalProps> = ({
  heroCount,
  onComplete,
}) => {
  const [checked, setChecked] = useState<Record<string, boolean>>({});
  const doneCount = Object.values(checked).filter(Boolean).length;
  const allDone = doneCount === CHECKLIST_ITEMS.length;

  const toggle = (id: string) =>
    setChecked((prev) => ({ ...prev, [id]: !prev[id] }));

  const checkAll = () => {
    const all: Record<string, boolean> = {};
    CHECKLIST_ITEMS.forEach((it) => {
      all[it.id] = true;
    });
    setChecked(all);
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/85 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="rpg-panel border border-amber-500/50 rounded-2xl max-w-xl w-full p-5 space-y-4 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="font-bold text-lg text-amber-50 font-fantasy flex items-center gap-2">
              <ClipboardCheck className="w-5 h-5 text-amber-400" /> 초기 세팅 가이드 (첫 피 · {heroCount}인)
            </h3>
            <p className="text-xs text-stone-400 mt-0.5">
              실물 보드 배치를 차례대로 확인하세요. 바로 시작하려면 건너뛸 수 있습니다.
            </p>
          </div>
          <button
            type="button"
            onClick={onComplete}
            className="p-1.5 rounded-lg hover:bg-stone-800 text-stone-400 hover:text-amber-100"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* 진행률 바 */}
        <div className="space-y-1">
          <div className="flex justify-between text-xs">
            <span className="text-stone-400">세팅 진행률</span>
            <span className="font-bold text-amber-300 font-mono">
              {doneCount} / {CHECKLIST_ITEMS.length}
            </span>
          </div>
          <div className="h-2 bg-stone-950 border border-amber-900/40 rounded-full overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-amber-600 to-emerald-400 transition-all"
              style={{ width: `${(doneCount / CHECKLIST_ITEMS.length) * 100}%` }}
            />
          </div>
        </div>

        {/* 체크리스트 */}
        <div className="space-y-2">
          {CHECKLIST_ITEMS.map((item) => {
            const isChecked = !!checked[item.id];
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => toggle(item.id)}
                className={`w-full text-left rounded-xl border p-3 flex items-start gap-3 transition ${
                  isChecked
                    ? "bg-emerald-950/45 border-emerald-500/60"
                    : "rpg-card hover:border-amber-600/60"
                }`}
              >
                {isChecked ? (
                  <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
                ) : (
                  <Circle className="w-5 h-5 text-stone-500 shrink-0 mt-0.5" />
                )}
                <div>
                  <div className="text-xs font-bold text-amber-100 font-fantasy">
                    {item.group}
                  </div>
                  <div className="text-xs text-stone-300 mt-0.5 leading-relaxed">
                    {item.text}
                  </div>
                </div>
              </button>
            );
          })}
        </div>

        <div className="flex items-center justify-between gap-2 pt-2 border-t border-amber-900/35">
          <button
            type="button"
            onClick={checkAll}
            className="px-3 py-2 rounded-xl bg-stone-900 hover:bg-stone-800 border border-stone-700 text-xs font-semibold text-stone-300 hover:text-amber-100"
          >
            전체 체크
          </button>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={onComplete}
              className="px-3 py-2 rounded-xl bg-stone-900 hover:bg-stone-800 border border-stone-700 text-xs font-semibold text-stone-300 hover:text-amber-100"
            >
              건너뛰기
            </button>
            <button
              type="button"
              onClick={onComplete}
              className={`px-4 py-2 rounded-xl text-xs font-bold border shadow font-fantasy transition ${
                allDone
                  ? "bg-gradient-to-b from-emerald-600 to-emerald-800 hover:from-emerald-500 hover:to-emerald-700 border-emerald-400/60 text-white"
                  : "bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border-amber-400/60 text-amber-50"
              }`}
            >
              세팅 완료 → 모험 시작
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
