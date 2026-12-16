import React, { useMemo, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import {
  Award,
  Backpack,
  Check,
  Coins,
  Compass,
  Copy,
  Crown,
  ExternalLink,
  Heart,
  Loader2,
  QrCode,
  ScrollText,
  Skull,
  Sparkles,
  Swords,
  Trophy,
  Volume2,
  Zap,
} from "lucide-react";
import { api } from "../lib/api";
import { getPartyName, heroNameKo } from "../lib/gameHelpers";
import { speakKorean } from "../lib/tts";
import type { GameEvent, GameState, StaticCatalog } from "../lib/types";
import { HeroPortrait } from "./HeroPortrait";

interface GameOverModalProps {
  catalog: StaticCatalog;
  state: GameState;
  events: GameEvent[];
  sessionId?: number;
  partyName?: string;
  isPreview?: boolean;
  onGoLobby: () => void;
  onDismiss: () => void;
}

const EPILOGUE_VICTORY =
  "마울러가 쓰러지고 숲의 안개가 걷혔다. 아린의 성문이 영웅들을 맞이한다.";
const EPILOGUE_DEFEAT =
  "고블린들이 어둠 속으로 사라졌다. 아린을 향한 그림자가 한층 짙어진다.";

const ITEM_KO_MAP: Record<string, string> = {
  wooden_shield: "나무 방패",
  chipped_greataxe: "금간 거대도끼",
  iron_longsword: "철제 장검",
  throwing_dagger: "투척용 단검",
  lucky_charm: "행운의 부적",
  yew_shortbow: "주목나무 단궁",
  iron_mace: "철제 메이스",
  oak_staff: "오크나무 지팡이",
  reapers_scythe: "사신의 낫",
  arcane_bolt: "신비한 화살",
  health_potion: "치유 물약",
  stamina_potion: "기력 물약",
  power_potion: "힘의 물약",
  fire_flask: "화염 플라스크",
  warding_talisman: "수호의 부적",
  treasure_chest: "보물 상자 (+50G)",
  curse_doll: "저주 인형",
  secret_passage: "비밀 통로",
  nothing: "빈 상자",
};

function resolveItemNameKo(catalog: StaticCatalog, raw: any): string {
  const itemId = typeof raw === "string" ? raw : String(raw?.id ?? raw?.card_id ?? raw ?? "");
  const base = itemId.split("#")[0];
  if (ITEM_KO_MAP[base]) return ITEM_KO_MAP[base];
  for (const cls of catalog.classes) {
    for (const eq of cls.starting_equipment) {
      if (eq.id === base && eq.name_ko) return eq.name_ko;
    }
  }
  return base.replace(/_/g, " ");
}

export const GameOverModal: React.FC<GameOverModalProps> = ({
  catalog,
  state,
  events,
  sessionId,
  partyName,
  isPreview = false,
  onGoLobby,
  onDismiss,
}) => {
  const [copied, setCopied] = useState(false);
  const [notionLoading, setNotionLoading] = useState(false);
  const [notionUrl, setNotionUrl] = useState<string | null>(null);
  const [notionError, setNotionError] = useState<string | null>(null);
  const heroesWon = state.winner === "heroes";
  const resolvedPartyName = partyName?.trim() || getPartyName(sessionId);
  const heroes = Object.values(state.heroes);

  const handlePublishNotionPlayLog = async () => {
    if (notionLoading) return;
    setNotionLoading(true);
    setNotionError(null);
    try {
      if (isPreview || !sessionId) {
        await new Promise((r) => setTimeout(r, 350));
        setNotionUrl("https://app.notion.com/p/4373854738fa81228d97ec129fd29c06");
        return;
      }
      const res = await api.finalizePlayLog(sessionId);
      if (res.notion?.uploaded && res.notion.url) {
        setNotionUrl(res.notion.url);
      } else {
        setNotionError(
          res.notion?.reason || "Notion 자동 업로드 설정(NOTION_TOKEN)을 확인해 주세요."
        );
      }
    } catch (e) {
      setNotionError(e instanceof Error ? e.message : "Notion 여행기 업로드에 실패했습니다.");
    } finally {
      setNotionLoading(false);
    }
  };
  const epilogue = heroesWon ? EPILOGUE_VICTORY : EPILOGUE_DEFEAT;

  const heroXpGain = 1;
  const overlordXpGain = heroesWon ? 1 : 2;

  // Descent 2nd 공식 규칙: 수색 카드 1장당 기본 25G + 보물 상자 추가 50G (+ 승리 시 퀘스트 보상 25G/인)
  const { totalSearchCards, partyGold } = useMemo(() => {
    let searchCount = 0;
    let gold = heroesWon ? heroes.length * 25 : 0;
    for (const h of heroes) {
      const cards = h.search_cards ?? [];
      searchCount += cards.length;
      for (const cid of cards) {
        if (cid === "treasure_chest") gold += 50;
        else if (cid !== "nothing") gold += 25;
      }
    }
    return { totalSearchCards: searchCount, partyGold: gold };
  }, [heroes, heroesWon]);

  const highlights = useMemo(() => {
    const withText = events.filter((e) => e.text && e.text.trim().length > 0);
    return withText.slice(-5).reverse();
  }, [events]);

  const buildPlayLogMarkdown = () => {
    const dateStr = new Date().toISOString().slice(0, 10);
    const resultLabel = heroesWon ? `${resolvedPartyName} 승리 🏆` : "어둠의 군주 승리 💀";
    const rewardLines = [
      `- 원정대 경험치: 각 영웅 **+${heroXpGain} XP**`,
      `- 어둠의 군주 경험치: **+${overlordXpGain} XP**`,
      `- 원정대 획득 골드: **${partyGold} 골드** (수색 카드 ${totalSearchCards}장 포함)`,
      heroesWon ? `- 아린(Arhynn) 상점 해금 · 1막 여정 개방` : `- 1막 여정 개방`,
    ].join("\n");

    const heroLines = heroes
      .map((h) => {
        const hp = Math.max(0, h.max_health - h.damage);
        const status = h.knocked_out ? "쓰러짐" : "생존";
        const equips = (h.equipment ?? []).map((id) => resolveItemNameKo(catalog, id));
        const loot = [...(h.search_cards ?? []), ...(h.shop_cards ?? [])].map((id) =>
          resolveItemNameKo(catalog, id)
        );
        const itemText =
          [...equips, ...loot].length > 0 ? ` · 아이템: ${[...equips, ...loot].join(", ")}` : "";
        return `- **${heroNameKo(catalog, h)}** (+${heroXpGain} XP): 체력 ${hp}/${h.max_health} · 피로 ${h.fatigue}/${h.stamina} (${status})${itemText}`;
      })
      .join("\n");

    const logLines =
      highlights.length > 0
        ? highlights.map((e) => `- ${e.text}`).join("\n")
        : "- 첫 피 전투 결산 완료";

    return [
      `# ⚔️ 모험 플레이 일지 — 첫 피 (First Blood)`,
      `- **날짜**: ${dateStr}`,
      `- **결과**: ${resultLabel} (${state.round}라운드 · 탈출 게이지 ${state.overlord_fatigue_tokens}/5)`,
      `- **결말**: "${epilogue}"`,
      ``,
      `## 💰 보상 · 골드 · 경험치`,
      rewardLines,
      ``,
      `## 🛡️ 원정대 최종 결산 & 아이템`,
      heroLines,
      ``,
      `## 📜 전투 하이라이트`,
      logLines,
    ].join("\n");
  };

  const handleCopyPlayLog = async () => {
    const md = buildPlayLogMarkdown();
    try {
      await navigator.clipboard.writeText(md);
      setCopied(true);
      setTimeout(() => setCopied(false), 2400);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = md;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
      setCopied(true);
      setTimeout(() => setCopied(false), 2400);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/85 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4">
      <div className="rpg-panel rounded-2xl max-w-2xl w-full max-h-[92vh] flex flex-col overflow-hidden shadow-[0_24px_60px_rgba(0,0,0,0.85)] border border-amber-500/55">
        {/* 상단 승패 배너 + 에필로그 내레이션 */}
        <div
          className={`px-5 pt-4 pb-3.5 border-b border-amber-800/45 text-center space-y-2 shrink-0 ${
            heroesWon
              ? "bg-gradient-to-b from-amber-950/65 via-stone-950/75 to-transparent"
              : "bg-gradient-to-b from-purple-950/75 via-stone-950/75 to-transparent"
          }`}
        >
          <div className="flex items-center justify-center gap-3">
            <div
              className={`w-11 h-11 rounded-full flex items-center justify-center border-2 shadow-lg shrink-0 ${
                heroesWon
                  ? "bg-gradient-to-b from-amber-600/35 to-emerald-950 border-amber-300/80 text-amber-200"
                  : "bg-gradient-to-b from-purple-700/40 to-stone-950 border-purple-400/80 text-purple-200"
              }`}
            >
              {heroesWon ? <Trophy className="w-6 h-6" /> : <Skull className="w-6 h-6" />}
            </div>
            <div className="text-left">
              <div className="text-[10px] font-bold tracking-[0.18em] uppercase text-amber-300/80 font-fantasy">
                프롤로그 · 첫 피 (First Blood) 결산
              </div>
              <h2 className="text-xl sm:text-2xl font-extrabold font-fantasy text-amber-50 leading-tight">
                {heroesWon ? `${resolvedPartyName} 승리!` : "어둠의 군주 승리!"}
              </h2>
            </div>
          </div>

          {/* 에필로그 대사 + edge-tts 낭독 버튼 */}
          <div className="rounded-xl bg-stone-950/80 border border-amber-500/30 px-3.5 py-2 flex flex-col sm:flex-row items-center justify-between gap-2 text-left">
            <p className="text-xs sm:text-sm text-amber-100/95 font-fantasy italic leading-snug">
              “{epilogue}”
            </p>
            <button
              type="button"
              onClick={() => speakKorean(epilogue)}
              className="shrink-0 px-2.5 py-1 rounded-lg bg-purple-900/80 hover:bg-purple-800 border border-amber-400/45 text-xs font-bold text-amber-100 flex items-center gap-1.5 transition"
            >
              <Volume2 className="w-3.5 h-3.5 text-amber-300" /> 결말 듣기
            </button>
          </div>
        </div>

        <div className="p-4 sm:p-5 space-y-3.5 overflow-y-auto flex-1">
          {/* 핵심 전투 · 골드 · 경험치 지표 */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center text-xs">
            <div className="rounded-xl rpg-card p-2.5">
              <div className="text-stone-400 text-[10px]">진행 라운드</div>
              <div className="text-base font-extrabold text-amber-100 font-fantasy mt-0.5">
                제 {state.round} 라운드
              </div>
            </div>
            <div className="rounded-xl rpg-card p-2.5">
              <div className="text-stone-400 text-[10px]">군주 탈출 게이지</div>
              <div className="text-base font-extrabold text-rose-300 font-mono mt-0.5">
                {state.overlord_fatigue_tokens} / 5
              </div>
            </div>
            <div className="rounded-xl rpg-card p-2.5 border-amber-500/40">
              <div className="text-amber-300/80 text-[10px] flex items-center justify-center gap-1">
                <Coins className="w-3 h-3" /> 원정대 골드
              </div>
              <div className="text-base font-extrabold text-amber-300 font-mono mt-0.5">
                +{partyGold} G
              </div>
            </div>
            <div className="rounded-xl rpg-card p-2.5 border-emerald-500/40">
              <div className="text-emerald-300/80 text-[10px] flex items-center justify-center gap-1">
                <Sparkles className="w-3 h-3" /> 획득 경험치
              </div>
              <div className="text-sm font-extrabold text-emerald-300 font-mono mt-1">
                영웅 +{heroXpGain} · 군주 +{overlordXpGain}
              </div>
            </div>
          </div>

          {/* 공식 퀘스트 보상 & 캠페인 진행 */}
          <div className="rounded-xl bg-gradient-to-r from-amber-950/45 via-stone-900/85 to-stone-950/90 border border-amber-500/40 p-3 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-amber-200 font-fantasy flex items-center gap-1.5">
                <Award className="w-4 h-4 text-amber-400" /> 퀘스트 보상 · 캠페인 진행
              </span>
              <span className="text-[11px] text-amber-300 font-mono">
                수색 전리품 {totalSearchCards}개
              </span>
            </div>
            <div className="flex flex-wrap gap-1.5 text-[11px]">
              <span className="px-2.5 py-1 rounded-lg bg-emerald-950/80 border border-emerald-500/50 text-emerald-200 font-semibold flex items-center gap-1">
                <Sparkles className="w-3 h-3" /> 각 영웅 XP +{heroXpGain}
              </span>
              <span className="px-2.5 py-1 rounded-lg bg-purple-950/80 border border-purple-500/60 text-purple-200 font-semibold flex items-center gap-1">
                <Crown className="w-3 h-3 text-amber-300" /> 어둠의 군주 XP +{overlordXpGain}
              </span>
              {heroesWon && (
                <span className="px-2.5 py-1 rounded-lg bg-amber-950/80 border border-amber-500/50 text-amber-200 font-semibold">
                  아린(Arhynn) 상점 해금
                </span>
              )}
              <span className="px-2.5 py-1 rounded-lg bg-stone-900 border border-amber-800/60 text-amber-100/90 font-semibold">
                1막 대륙 여정 개방
              </span>
            </div>
          </div>

          {/* 원정대 최종 상태 + 보유 장비 & 획득 아이템 */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-bold text-amber-300/85 font-fantasy">
                원정대 최종 결산 · 보유 장비 및 전리품
              </span>
              <span className="text-[10px] text-stone-400">
                ⚔️ 기본 장비 · 🎒 수색/상점 아이템
              </span>
            </div>
            <div className="grid sm:grid-cols-2 gap-2">
              {heroes.map((h) => {
                const hp = Math.max(0, h.max_health - h.damage);
                const hpPct = Math.max(0, (hp / h.max_health) * 100);
                const fatPct = Math.min(100, (h.fatigue / Math.max(1, h.stamina)) * 100);
                const equips = h.equipment ?? [];
                const loot = [...(h.search_cards ?? []), ...(h.shop_cards ?? [])];

                return (
                  <div key={h.id} className="rounded-xl rpg-card p-2.5 space-y-2">
                    <div className="flex items-center gap-2.5">
                      <HeroPortrait
                        heroId={h.id}
                        className={`w-10 h-10 shrink-0 ${h.knocked_out ? "grayscale opacity-65" : ""}`}
                      />
                      <div className="min-w-0 flex-1 space-y-1">
                        <div className="flex items-center justify-between gap-1">
                          <span className="font-bold text-xs text-amber-50 font-fantasy truncate">
                            {heroNameKo(catalog, h)}
                          </span>
                          <div className="flex items-center gap-1 shrink-0">
                            <span className="px-1.5 py-0.5 rounded bg-amber-950/90 border border-amber-500/50 text-[10px] font-bold text-amber-200 font-mono">
                              +{heroXpGain} XP
                            </span>
                            <span
                              className={`px-1.5 py-0.5 rounded text-[10px] font-bold border ${
                                h.knocked_out
                                  ? "bg-rose-950 border-rose-700 text-rose-300"
                                  : "bg-emerald-950/90 border-emerald-600/60 text-emerald-300"
                              }`}
                            >
                              {h.knocked_out ? "쓰러짐" : "생존"}
                            </span>
                          </div>
                        </div>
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

                    {/* 보유 장비 및 획득 아이템 */}
                    <div className="flex flex-wrap gap-1 pt-1.5 border-t border-amber-900/30">
                      {equips.map((id, idx) => (
                        <span
                          key={`eq-${id}-${idx}`}
                          className="px-1.5 py-0.5 rounded bg-stone-950/90 border border-stone-700/80 text-[10px] text-stone-200 flex items-center gap-1"
                        >
                          <Swords className="w-2.5 h-2.5 text-amber-400/80" />
                          {resolveItemNameKo(catalog, id)}
                        </span>
                      ))}
                      {loot.map((id, idx) => (
                        <span
                          key={`loot-${id}-${idx}`}
                          className="px-1.5 py-0.5 rounded bg-amber-950/85 border border-amber-500/60 text-[10px] font-semibold text-amber-200 flex items-center gap-1"
                        >
                          <Backpack className="w-2.5 h-2.5 text-amber-300" />
                          {resolveItemNameKo(catalog, id)}
                        </span>
                      ))}
                      {equips.length === 0 && loot.length === 0 && (
                        <span className="text-[10px] text-stone-500">보유 아이템 없음</span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* 전투 하이라이트 연대기 + Notion 여행기 QR & 일지 복사 */}
          <div className="rounded-xl rpg-card p-3 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-bold text-amber-200 font-fantasy flex items-center gap-1.5">
                <ScrollText className="w-4 h-4 text-amber-400" /> 모험 연대기 · Notion 여행기
              </span>
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  disabled={notionLoading}
                  onClick={handlePublishNotionPlayLog}
                  className="px-2.5 py-1 rounded-lg bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-300/60 disabled:opacity-50 text-[11px] font-bold text-amber-50 flex items-center gap-1.5 shadow transition"
                >
                  {notionLoading ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" /> 여행기 생성 중...
                    </>
                  ) : (
                    <>
                      <QrCode className="w-3.5 h-3.5" /> Notion 여행기 QR
                    </>
                  )}
                </button>
                <button
                  type="button"
                  onClick={handleCopyPlayLog}
                  className={`px-2.5 py-1 rounded-lg border text-[11px] font-bold flex items-center gap-1 transition ${
                    copied
                      ? "bg-emerald-900/90 border-emerald-400/70 text-emerald-100"
                      : "bg-stone-900 hover:bg-stone-800 border-amber-700/60 text-amber-200"
                  }`}
                >
                  {copied ? (
                    <>
                      <Check className="w-3.5 h-3.5" /> 복사 완료!
                    </>
                  ) : (
                    <>
                      <Copy className="w-3.5 h-3.5" /> 마크다운 복사
                    </>
                  )}
                </button>
              </div>
            </div>

            {/* Notion 여행기 QR 카드 */}
            {notionUrl && (
              <div className="rounded-xl bg-stone-950/90 border border-amber-400/55 p-3 flex flex-col sm:flex-row items-center gap-3">
                <div className="bg-amber-50 p-2 rounded-xl border border-amber-300/70 shadow shrink-0">
                  <QRCodeSVG value={notionUrl} size={104} bgColor="#fffbeb" fgColor="#1c1917" />
                </div>
                <div className="min-w-0 flex-1 space-y-1 text-center sm:text-left">
                  <div className="text-xs font-bold text-amber-100 font-fantasy">
                    오늘의 모험 여행기가 Notion에 기록되었습니다!
                  </div>
                  <p className="text-[11px] text-stone-300 leading-relaxed">
                    테이블의 원정대원들이 스마트폰으로 QR 코드를 스캔하면 오늘의 여행기를 바로 읽을 수 있습니다.
                  </p>
                  <a
                    href={notionUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-[11px] font-bold text-amber-300 hover:text-amber-200 underline"
                  >
                    Notion 여행기 열기 <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
              </div>
            )}

            {notionError && (
              <div className="rounded-lg bg-rose-950/75 border border-rose-700/70 px-2.5 py-1.5 text-[11px] text-rose-200">
                {notionError} (우측 <b>마크다운 복사</b>로 바로 붙여넣을 수 있습니다.)
              </div>
            )}

            <div className="space-y-1 max-h-24 overflow-y-auto pr-1 text-xs text-stone-300">
              {highlights.length > 0 ? (
                highlights.map((ev, i) => (
                  <div
                    key={i}
                    className="rounded-lg bg-stone-950/70 border border-stone-800/80 px-2.5 py-1.5"
                  >
                    {ev.text}
                  </div>
                ))
              ) : (
                <div className="text-stone-400 text-[11px]">
                  첫 피 전투의 마지막 기록이 연대기에 저장되었습니다.
                </div>
              )}
            </div>
          </div>
        </div>

        {/* 고정 하단 액션 버튼 */}
        <div className="px-4 sm:px-5 py-3 border-t border-amber-900/40 bg-stone-950/60 flex flex-col sm:flex-row gap-2.5 shrink-0">
          <button
            type="button"
            onClick={onDismiss}
            className="sm:flex-1 py-2.5 px-4 rounded-xl bg-stone-900 hover:bg-stone-800 border border-amber-900/50 text-xs font-semibold text-amber-100/90 transition"
          >
            전장 계속 살펴보기
          </button>
          <button
            type="button"
            onClick={onGoLobby}
            className="sm:flex-[1.5] py-2.5 px-4 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-300/60 text-xs sm:text-sm font-bold text-amber-50 flex items-center justify-center gap-1.5 shadow-lg font-fantasy transition"
          >
            <Compass className="w-4 h-4" /> 다음 1막 여정(대륙 지도)으로 →
          </button>
        </div>
      </div>
    </div>
  );
};
