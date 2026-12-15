import React from "react";
import {
  CheckCircle2,
  Crown,
  Gamepad2,
  Heart,
  Skull,
  Smartphone,
  Swords,
  Zap,
} from "lucide-react";
import { heroNameKo, heroShortKo, monsterNameKo } from "../lib/gameHelpers";
import type { GameState, StaticCatalog } from "../lib/types";
import { HeroPortrait } from "./HeroPortrait";

interface PartyOverviewPanelProps {
  catalog: StaticCatalog;
  state: GameState;
  directControlOpen: boolean;
  onToggleDirectControl: () => void;
  onSelectHeroForControl: (heroId: string) => void;
  onOpenQr?: () => void;
}

/**
 * 공용 화면(테이블 중앙) 우측 기본 패널:
 * - 지금 누구의 순서인지 자동 표시
 * - 원정대 전원 초상화 · 체력/피로 · 진행 상태 한눈에 보기
 * - 몬스터 현황 요약 (마울러 + 고블린)
 * - 평소에는 관전·현황 중심으로 깔끔하게 유지하고, 노트북 1대 플레이 시 '직접 조작 열기' 토글 제공
 */
export const PartyOverviewPanel: React.FC<PartyOverviewPanelProps> = ({
  catalog,
  state,
  directControlOpen,
  onToggleDirectControl,
  onSelectHeroForControl,
  onOpenQr,
}) => {
  const heroes = Object.values(state.heroes);
  const doneSet = new Set(state.done_heroes || []);
  const activeHero = state.active ? state.heroes[state.active] : null;
  const monsters = Object.values(state.monsters);
  const mauler = monsters.find((m) => m.is_mauler);
  const goblins = monsters.filter((m) => !m.is_mauler);

  return (
    <div className="space-y-3">
      {/* 현재 순서 자동 안내 배너 */}
      <div
        className={`rounded-xl border p-3 flex items-center gap-3 ${
          activeHero
            ? "bg-gradient-to-r from-emerald-950/85 via-stone-900/95 to-stone-950 border-emerald-500/60 shadow"
            : "rpg-card"
        }`}
      >
        {activeHero ? (
          <>
            <HeroPortrait heroId={activeHero.id} className="w-12 h-12 shrink-0" />
            <div className="min-w-0 flex-1">
              <div className="text-[10px] font-bold text-emerald-300 tracking-wider uppercase">
                현재 차례 진행 중
              </div>
              <div className="font-bold text-base font-fantasy text-amber-50 truncate">
                {heroNameKo(catalog, activeHero)}
              </div>
              <div className="text-[11px] text-stone-300">
                남은 행동 <b className="text-emerald-300">{state.actions_left}회</b> · 이동 점수{" "}
                <b className="text-amber-300">{state.movement_points}</b>
              </div>
            </div>
          </>
        ) : (
          <div className="flex-1 space-y-1">
            <div className="text-[11px] font-bold text-amber-300 flex items-center gap-1.5">
              <Swords className="w-3.5 h-3.5" /> 영웅 차례 대기 중
            </div>
            <div className="text-xs text-stone-300">
              아직 행동하지 않은 영웅이 스마트폰에서 턴을 시작하세요.
            </div>
          </div>
        )}
      </div>

      {/* 원정대 현황 카드 리스트 */}
      <div className="space-y-2">
        <div className="flex items-center justify-between text-[11px] text-amber-300/80 px-0.5">
          <span className="font-bold font-fantasy">원정대 현황</span>
          <span className="text-stone-400">
            완료 {doneSet.size} / {heroes.length}
          </span>
        </div>

        {heroes.map((h) => {
          const isActive = state.active === h.id;
          const isDone = doneSet.has(h.id);
          const hp = Math.max(0, h.max_health - h.damage);
          const hpPct = Math.max(0, (hp / h.max_health) * 100);
          const fatPct = Math.min(100, (h.fatigue / Math.max(1, h.stamina)) * 100);

          return (
            <div
              key={h.id}
              onClick={() => {
                onSelectHeroForControl(h.id);
              }}
              className={`rounded-xl p-2.5 border transition cursor-pointer flex items-center gap-2.5 ${
                isActive
                  ? "bg-emerald-950/40 border-emerald-500/70"
                  : isDone
                    ? "rpg-card opacity-70 hover:opacity-95"
                    : "rpg-card hover:border-amber-500/60"
              }`}
            >
              <HeroPortrait
                heroId={h.id}
                className={`w-10 h-10 shrink-0 ${h.knocked_out ? "grayscale opacity-60" : ""}`}
              />
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex items-center justify-between gap-1">
                  <span className="font-bold text-xs text-amber-50 font-fantasy truncate">
                    {heroShortKo(catalog, h)}
                  </span>
                  {h.knocked_out ? (
                    <span className="px-1.5 py-0.5 rounded bg-rose-950 border border-rose-700 text-[10px] font-bold text-rose-300">
                      쓰러짐
                    </span>
                  ) : isActive ? (
                    <span className="px-1.5 py-0.5 rounded bg-emerald-900/90 border border-emerald-400/70 text-[10px] font-bold text-emerald-200">
                      진행 중
                    </span>
                  ) : isDone ? (
                    <span className="text-[10px] text-stone-400 flex items-center gap-0.5 font-semibold">
                      <CheckCircle2 className="w-3 h-3 text-emerald-500" /> 완료
                    </span>
                  ) : (
                    <span className="text-[10px] text-amber-300/75">대기</span>
                  )}
                </div>

                {/* 컴팩트 체력 & 피로 바 */}
                <div className="grid grid-cols-2 gap-2 text-[10px] font-mono">
                  <div className="space-y-0.5">
                    <div className="flex items-center justify-between text-rose-300">
                      <span className="flex items-center gap-0.5">
                        <Heart className="w-2.5 h-2.5" /> 체력
                      </span>
                      <span>
                        {hp}/{h.max_health}
                      </span>
                    </div>
                    <div className="h-1.5 rounded-full bg-stone-950 overflow-hidden">
                      <div className="h-full bg-rose-500" style={{ width: `${hpPct}%` }} />
                    </div>
                  </div>
                  <div className="space-y-0.5">
                    <div className="flex items-center justify-between text-amber-300">
                      <span className="flex items-center gap-0.5">
                        <Zap className="w-2.5 h-2.5" /> 피로
                      </span>
                      <span>
                        {h.fatigue}/{h.stamina}
                      </span>
                    </div>
                    <div className="h-1.5 rounded-full bg-stone-950 overflow-hidden">
                      <div className="h-full bg-amber-400" style={{ width: `${fatPct}%` }} />
                    </div>
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* 전장 몬스터 현황 요약 */}
      <div className="rounded-xl rpg-card p-3 space-y-2 text-xs">
        <div className="flex items-center justify-between">
          <span className="font-bold text-rose-300 font-fantasy flex items-center gap-1.5">
            <Skull className="w-3.5 h-3.5" /> 전장 적군 현황
          </span>
          <span className="text-[11px] text-stone-400">총 {monsters.length}체</span>
        </div>

        {mauler && (
          <div className="flex items-center justify-between bg-stone-950/75 border border-purple-800/50 rounded-lg px-2.5 py-1.5">
            <span className="font-bold text-amber-200 flex items-center gap-1">
              <Crown className="w-3.5 h-3.5 text-amber-300" /> {monsterNameKo(mauler)}
            </span>
            <span className="font-mono text-rose-300 font-bold">
              HP {Math.max(0, mauler.max_health - mauler.damage)}/{mauler.max_health}
            </span>
          </div>
        )}

        <div className="flex items-center justify-between text-[11px] text-stone-300 px-0.5">
          <span>남은 고블린 궁수</span>
          <span className="font-mono text-amber-200 font-bold">{goblins.length}마리</span>
        </div>
      </div>

      {/* 하단 제어: 스마트폰 QR 안내 + 노트북 직접 조작 토글 */}
      <div className="grid grid-cols-2 gap-2 pt-1">
        {onOpenQr && (
          <button
            type="button"
            onClick={onOpenQr}
            className="py-2 px-2.5 rounded-xl bg-stone-900/90 hover:bg-stone-800 border border-amber-800/60 text-xs font-semibold text-amber-200 flex items-center justify-center gap-1.5 transition"
          >
            <Smartphone className="w-3.5 h-3.5 text-amber-400" /> 폰으로 조작
          </button>
        )}
        <button
          type="button"
          onClick={onToggleDirectControl}
          className={`${onOpenQr ? "" : "col-span-2"} py-2 px-2.5 rounded-xl border text-xs font-bold flex items-center justify-center gap-1.5 transition ${
            directControlOpen
              ? "bg-amber-800/90 border-amber-400/70 text-amber-50"
              : "bg-stone-900/90 hover:bg-stone-800 border-stone-700 text-stone-300 hover:text-amber-100"
          }`}
        >
          <Gamepad2 className="w-3.5 h-3.5" />
          {directControlOpen ? "직접 조작 닫기" : "직접 조작 열기"}
        </button>
      </div>
    </div>
  );
};
