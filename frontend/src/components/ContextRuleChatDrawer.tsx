import React, { useMemo, useState } from "react";
import { BookOpen, Crosshair, Send, Sparkles, X } from "lucide-react";
import { api } from "../lib/api";
import {
  computeAttackAndLos,
  getUnitAttackProfile,
  heroNameKo,
  monsterNameKo,
} from "../lib/gameHelpers";
import type { GameState, StaticCatalog } from "../lib/types";

interface ContextRuleChatDrawerProps {
  catalog: StaticCatalog;
  state: GameState;
  heroId: string;
  selectedTargetId: string | null;
  /** 390px 미리보기 프레임 내부에서는 absolute, 실제 기기에서는 fixed */
  framed?: boolean;
  isPreview?: boolean;
}

interface ChatEntry {
  question: string;
  answer: string;
  contextTag: string;
  citation?: string;
}

export const ContextRuleChatDrawer: React.FC<ContextRuleChatDrawerProps> = ({
  catalog,
  state,
  heroId,
  selectedTargetId,
  framed = false,
  isPreview = false,
}) => {
  const [open, setOpen] = useState(false);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [entries, setEntries] = useState<ChatEntry[]>([]);

  const hero = state.heroes[heroId];
  const targetMonster = selectedTargetId ? state.monsters[selectedTargetId] : null;

  const liveContext = useMemo(() => {
    if (!hero) return null;
    const heroName = heroNameKo(catalog, hero);
    const profile = getUnitAttackProfile(catalog, state, { kind: "hero", id: hero.id });
    const cls = catalog.classes.find((c) => c.id === hero.class_id);
    const weapon = cls?.starting_equipment.find(
      (eq) =>
        Boolean(eq.id) &&
        hero.equipment.includes(eq.id!) &&
        (eq.attack_type === "melee" || eq.attack_type === "ranged")
    );
    const weaponName = weapon?.name_ko || (profile.attackType === "ranged" ? "원거리 무기" : "근접 무기");

    let targetName: string | null = null;
    let targetDist: number | null = null;
    let targetLosClear: boolean | null = null;

    if (targetMonster && hero.position) {
      targetName = monsterNameKo(targetMonster);
      const tCells = targetMonster.cells?.length ? targetMonster.cells : [targetMonster.position];
      targetDist = Math.min(
        ...tCells.map(([tx, ty]) =>
          Math.max(Math.abs(hero.position![0] - tx), Math.abs(hero.position![1] - ty))
        )
      );
      const losInfo = computeAttackAndLos(catalog, state, catalog.map.cells, {
        kind: "hero",
        id: hero.id,
      });
      const matched = losInfo?.losLines.find((l) => l.targetId === targetMonster.id);
      if (matched) {
        targetLosClear = matched.clear;
      } else {
        targetLosClear = targetDist <= profile.maxRange ? false : null;
      }
    }

    const searchCount = (hero.search_cards?.length ?? 0) + (hero.shop_cards?.length ?? 0);

    return {
      heroName,
      weaponName,
      attackType: profile.attackType,
      maxRange: profile.maxRange,
      targetName,
      targetDist,
      targetLosClear,
      searchCount,
    };
  }, [catalog, state, hero, targetMonster]);

  const quickQuestions = useMemo(() => {
    const list: string[] = [];
    if (liveContext?.targetName) {
      list.push(
        `${liveContext.targetName}에게 주사위가 몇 나오면 공격이 가능한가요?`
      );
    } else {
      list.push("원거리 공격 시 주사위 사거리는 어떻게 계산하나요?");
    }
    list.push("수색 후 나온 아이템을 지금 바로 쓸 수 있나요?");
    list.push("물 칸을 지나갈 때 이동력은 얼마나 드나요?");
    return list;
  }, [liveContext?.targetName]);

  const buildLocalContextAnswer = (q: string): { answer: string; citation: string } => {
    const lower = q.toLowerCase();
    if (
      liveContext &&
      (lower.includes("주사위") || lower.includes("공격") || lower.includes("사거리"))
    ) {
      if (liveContext.targetName && liveContext.targetDist !== null) {
        if (liveContext.attackType === "melee") {
          if (liveContext.targetDist <= 1) {
            return {
              answer: `${liveContext.heroName}의 ${liveContext.weaponName}(근접)은 현재 ${liveContext.targetName}와 인접(거리 1)해 있어 바로 공격할 수 있습니다. 파랑 주사위에서 X(빗나감)만 나오지 않으면 명중합니다.`,
              citation: "규칙서 · 근접 공격 (p.12)",
            };
          }
          return {
            answer: `${liveContext.heroName}의 ${liveContext.weaponName}은 근접 무기(사거리 1)입니다. 현재 ${liveContext.targetName}까지 거리가 ${liveContext.targetDist}칸이므로, 먼저 인접 칸까지 ${liveContext.targetDist - 1}칸 이상 이동해야 공격할 수 있습니다.`,
            citation: "규칙서 · 근접 공격 사거리 (p.12)",
          };
        }
        const losNote =
          liveContext.targetLosClear === false
            ? " 다만 현재 벽이나 다른 피규어에 시야선이 가려져 있어 먼저 시야가 트이는 칸으로 이동해야 합니다."
            : " 시야선이 확보된 상태라면 공격 가능합니다.";
        return {
          answer: `${liveContext.heroName}의 ${liveContext.weaponName}(원거리 최대 사거리 ${liveContext.maxRange}) 기준, 현재 ${liveContext.targetName}까지 거리는 ${liveContext.targetDist}칸입니다. 공격 주사위의 사거리 합계가 ${liveContext.targetDist} 이상(X 빗나감 제외) 나오면 명중합니다.${losNote}`,
          citation: "규칙서 · 원거리 공격 & 시야선 (p.12)",
        };
      }
      return {
        answer:
          "원거리 공격은 목표까지 거리(대각선 포함 칸 수) 이상의 사거리 합계가 주사위에서 나와야 명중합니다. 근접 무기는 인접(거리 1) 대상만 공격할 수 있습니다.",
        citation: "규칙서 · 공격과 사거리 (p.12)",
      };
    }

    if (lower.includes("수색") || lower.includes("아이템") || lower.includes("물약")) {
      return {
        answer:
          "수색 행동(1행동)으로 획득한 물약·소모품 카드는 영웅의 차례라면 별도 행동 소모 없이 즉시 사용할 수 있습니다. 단, 장비(무기·방패 등) 교체는 턴 중 자유롭게 장착하되 공격 도중에는 바꿀 수 없습니다.",
        citation: "규칙서 · 수색 & 아이템 사용 (p.10)",
      };
    }

    if (lower.includes("물")) {
      return {
        answer:
          "물(파란 테두리) 칸에 진입할 때는 일반 칸(1)이 아니라 이동 점수 2가 소모됩니다. 단, 물 칸에서 일반 땅 칸으로 나올 때는 1만 소모됩니다.",
        citation: "규칙서 · 지형과 물 칸 (p.16)",
      };
    }

    return {
      answer:
        "현재 오프라인 미리보기 모드입니다. 라이브 서버와 연결되면 룰북·FAQ 전체를 검색해 출처 페이지와 함께 정확히 답변해 드립니다.",
      citation: "고대의 룰 서적",
    };
  };

  const submitQuestion = async (rawQ: string) => {
    const trimmed = rawQ.trim();
    if (!trimmed || loading) return;
    setLoading(true);

    const ctxParts: string[] = [];
    if (liveContext) {
      ctxParts.push(
        `영웅=${liveContext.heroName}(${liveContext.weaponName}/${
          liveContext.attackType === "ranged" ? `원거리 ${liveContext.maxRange}` : "근접 1"
        })`
      );
      if (liveContext.targetName && liveContext.targetDist !== null) {
        ctxParts.push(
          `선택대상=${liveContext.targetName}(거리 ${liveContext.targetDist}칸${
            liveContext.targetLosClear === false ? ", 시야차단" : ""
          })`
        );
      }
    }
    const contextTag = ctxParts.join(" · ") || "현재 전황";

    try {
      if (isPreview) {
        await new Promise((r) => setTimeout(r, 280));
        const local = buildLocalContextAnswer(trimmed);
        setEntries((prev) => [
          { question: trimmed, answer: local.answer, contextTag, citation: local.citation },
          ...prev,
        ]);
      } else {
        const enriched = `[현재 전황: ${contextTag}] ${trimmed}`;
        const ans = await api.askRules(enriched);
        setEntries((prev) => [
          {
            question: trimmed,
            answer: ans.answer,
            contextTag,
            citation: ans.citations[0]?.label,
          },
          ...prev,
        ]);
      }
      setQuestion("");
    } catch {
      const fallback = buildLocalContextAnswer(trimmed);
      setEntries((prev) => [
        {
          question: trimmed,
          answer: fallback.answer,
          contextTag,
          citation: fallback.citation,
        },
        ...prev,
      ]);
      setQuestion("");
    } finally {
      setLoading(false);
    }
  };

  const posClass = framed ? "absolute left-3 bottom-3 z-40" : "fixed left-4 bottom-4 z-40";

  return (
    <div className={posClass}>
      {/* 간이 룰 질문 대화창 */}
      {open && (
        <div
          className={`mb-2.5 ${
            framed ? "w-[358px] max-w-[calc(100vw-48px)]" : "w-[340px] sm:w-[390px] max-w-[calc(100vw-32px)]"
          } rpg-panel border border-amber-500/60 rounded-2xl shadow-[0_18px_48px_rgba(0,0,0,0.85)] overflow-hidden flex flex-col`}
        >
          {/* 헤더 */}
          <div className="px-3.5 py-2.5 bg-gradient-to-r from-amber-950/85 via-stone-900 to-stone-950 border-b border-amber-800/50 flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              <BookOpen className="w-4 h-4 text-amber-400" />
              <span className="font-bold text-xs text-amber-100 font-fantasy">
                전황 연동 룰 질문
              </span>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="p-1 rounded-lg hover:bg-stone-800 text-stone-400 hover:text-amber-100"
              aria-label="룰 질문 창 닫기"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* 현재 전황 자동 첨부 배지 */}
          {liveContext && (
            <div className="px-3 py-2 bg-stone-950/90 border-b border-amber-900/35 flex flex-wrap items-center gap-1.5 text-[10px]">
              <span className="text-amber-400/90 font-bold flex items-center gap-0.5">
                <Sparkles className="w-3 h-3" /> 자동 첨부:
              </span>
              <span className="px-1.5 py-0.5 rounded bg-stone-900 border border-amber-800/50 text-amber-100">
                {liveContext.heroName} ({liveContext.weaponName})
              </span>
              {liveContext.targetName && liveContext.targetDist !== null && (
                <span className="px-1.5 py-0.5 rounded bg-rose-950/80 border border-rose-500/50 text-rose-200 flex items-center gap-1">
                  <Crosshair className="w-2.5 h-2.5" />
                  {liveContext.targetName} · 거리 {liveContext.targetDist}
                  {liveContext.targetLosClear === false ? " (시야 차단)" : ""}
                </span>
              )}
            </div>
          )}

          {/* 대화 내용 + 상황 맞춤 추천 질문 */}
          <div className="p-3 space-y-2.5 max-h-[260px] overflow-y-auto">
            {entries.length === 0 ? (
              <div className="space-y-2">
                <p className="text-[11px] text-stone-400 leading-relaxed">
                  지도에서 몬스터를 눌러둔 상태로 물어보면 거리·무기·시야선을 함께 계산해 답변합니다.
                </p>
                <div className="flex flex-col gap-1.5">
                  {quickQuestions.map((q) => (
                    <button
                      key={q}
                      type="button"
                      disabled={loading}
                      onClick={() => submitQuestion(q)}
                      className="text-left text-[11px] px-2.5 py-1.5 rounded-lg rpg-card hover:border-amber-500/60 text-amber-100/90 transition"
                    >
                      “{q}”
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="space-y-2">
                {entries.map((entry, idx) => (
                  <div key={idx} className="rounded-xl rpg-card p-2.5 space-y-1.5 text-xs">
                    <div className="text-[10px] text-amber-300/70 truncate">
                      {entry.contextTag}
                    </div>
                    <div className="font-bold text-amber-100 font-fantasy">질문 · {entry.question}</div>
                    <p className="text-stone-200 leading-relaxed text-[11px] whitespace-pre-wrap">
                      {entry.answer}
                    </p>
                    {entry.citation && (
                      <div className="text-[10px] text-amber-300/80 pt-1 border-t border-amber-900/30">
                        📖 {entry.citation}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* 입력창 */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submitQuestion(question);
            }}
            className="p-2.5 border-t border-amber-900/40 bg-stone-950/85 flex gap-1.5"
          >
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="지금 상황에 대해 룰을 물어보세요..."
              className="flex-1 bg-stone-900 border border-amber-900/50 rounded-xl px-3 py-1.5 text-xs text-amber-50 placeholder:text-stone-500 focus:outline-none focus:border-amber-400"
            />
            <button
              type="submit"
              disabled={loading || !question.trim()}
              className="px-3 py-1.5 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-400/50 disabled:opacity-40 text-xs font-bold text-amber-50 flex items-center gap-1"
            >
              <Send className="w-3.5 h-3.5" />
            </button>
          </form>
        </div>
      )}

      {/* 왼쪽 하단 Floating Button */}
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className={`relative px-3.5 py-2.5 rounded-full border shadow-[0_8px_24px_rgba(0,0,0,0.75)] font-bold text-xs flex items-center gap-1.5 transition font-fantasy ${
          open
            ? "bg-stone-900 border-amber-400 text-amber-200"
            : "bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border-amber-300/70 text-amber-50"
        }`}
      >
        <BookOpen className="w-4 h-4" />
        <span>룰 질문</span>
        {liveContext?.targetName && !open && (
          <span
            className="w-2 h-2 rounded-full bg-rose-400 ring-2 ring-amber-950"
            title="선택한 대상 정보 자동 첨부됨"
          />
        )}
      </button>
    </div>
  );
};
