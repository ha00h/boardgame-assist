import React, { useState } from "react";
import { AlertTriangle, BookOpen, Send } from "lucide-react";
import { api } from "../lib/api";
import type { RagAnswer } from "../lib/types";

const SAMPLE_QUESTIONS = [
  "시야선(Line of Sight)이 막히는 기준이 뭐야?",
  "기절(Stunned) 상태는 어떻게 해제해?",
  "첫 피(First Blood) 승리 조건 알려줘",
  "모노폴리 호텔 가격은 얼마야?",
];

export const RuleMasterPanel: React.FC = () => {
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState<RagAnswer[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (q: string) => {
    const trimmed = q.trim();
    if (!trimmed || loading) return;
    setLoading(true);
    setError(null);
    try {
      const ans = await api.askRules(trimmed);
      setHistory((prev) => [ans, ...prev]);
      setQuestion("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "질문 처리 중 오류가 발생했습니다.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-1.5">
        {SAMPLE_QUESTIONS.map((q) => (
          <button
            key={q}
            type="button"
            disabled={loading}
            onClick={() => submit(q)}
            className="text-[11px] px-2.5 py-1 rounded-lg rpg-card hover:border-amber-500/60 text-amber-100/85 text-left transition"
          >
            {q}
          </button>
        ))}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit(question);
        }}
        className="flex gap-2"
      >
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="고대의 룰 서적에 물어보세요..."
          className="flex-1 bg-stone-950/90 border border-amber-900/50 rounded-xl px-3 py-2 text-xs text-amber-50 placeholder:text-stone-500 focus:outline-none focus:border-amber-500"
        />
        <button
          type="submit"
          disabled={loading || !question.trim()}
          className="px-3 py-2 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-400/50 disabled:opacity-40 text-xs font-bold text-amber-50 flex items-center gap-1"
        >
          <Send className="w-3.5 h-3.5" />
          {loading ? "탐색중" : "질문"}
        </button>
      </form>

      {error && (
        <div className="rounded-lg bg-rose-950/80 border border-rose-700/80 p-2.5 text-xs text-rose-200">
          {error}
        </div>
      )}

      <div className="space-y-2.5 max-h-[380px] overflow-y-auto pr-1">
        {history.map((item, idx) => (
          <div
            key={idx}
            className={`rounded-xl border p-3 text-xs space-y-2 ${
              item.abstained
                ? "bg-amber-950/45 border-amber-600/70"
                : "rpg-card"
            }`}
          >
            <div className="font-semibold text-amber-200 font-fantasy">Q. {item.question}</div>
            {item.abstained && (
              <div className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-900/80 text-amber-200 text-[10px] font-bold">
                <AlertTriangle className="w-3 h-3" /> 근거 부족 보류
              </div>
            )}
            <p className="text-amber-50/90 leading-relaxed whitespace-pre-wrap">{item.answer}</p>
            {item.citations.length > 0 && (
              <div className="flex flex-wrap gap-1 pt-1.5 border-t border-amber-900/40">
                {item.citations.map((c) => (
                  <span
                    key={c.chunk_id}
                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-stone-950/90 border border-amber-700/50 text-amber-200 text-[10px]"
                  >
                    <BookOpen className="w-3 h-3 text-amber-400" /> {c.label}
                  </span>
                ))}
              </div>
            )}
            <div className="text-[10px] text-stone-500">
              유사도 {item.top_dense_score.toFixed(3)} · {item.latency_ms}ms
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
