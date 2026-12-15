import React from "react";
import { QRCodeSVG } from "qrcode.react";
import { Smartphone, X } from "lucide-react";
import { heroNameKo } from "../lib/gameHelpers";
import type { HeroState, StaticCatalog } from "../lib/types";
import { HeroPortrait } from "./HeroPortrait";

interface QrJoinModalProps {
  catalog: StaticCatalog;
  sessionId: number;
  lanIp: string;
  heroes: HeroState[];
  onClose: () => void;
}

export const QrJoinModal: React.FC<QrJoinModalProps> = ({
  catalog,
  sessionId,
  lanIp,
  heroes,
  onClose,
}) => {
  const port = window.location.port ? `:${window.location.port}` : "";
  const baseUrl = `${window.location.protocol}//${lanIp}${port}`;

  return (
    <div className="fixed inset-0 z-50 bg-black/85 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="rpg-panel border border-amber-500/50 rounded-2xl max-w-3xl w-full p-5 space-y-4 shadow-2xl max-h-[90vh] overflow-y-auto">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="font-bold text-lg text-amber-50 font-fantasy flex items-center gap-2">
              <Smartphone className="w-5 h-5 text-amber-400" /> 영웅별 모바일 합류 (모험 #{sessionId})
            </h3>
            <p className="text-xs text-stone-400 mt-0.5">
              같은 Wi-Fi에 연결된 스마트폰 카메라로 본인 영웅의 QR 코드를 스캔하세요.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-stone-800 text-stone-400 hover:text-amber-100"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* 영웅별 개별 QR 코드 카드 */}
        <div className="grid sm:grid-cols-3 gap-3">
          {heroes.map((h) => {
            const heroUrl = `${baseUrl}/#/play/${sessionId}/${h.id}`;
            const koName = heroNameKo(catalog, h);
            return (
              <div
                key={h.id}
                className="rounded-xl rpg-card p-3.5 flex flex-col items-center gap-2.5"
              >
                <div className="flex items-center gap-2">
                  <HeroPortrait heroId={h.id} className="w-8 h-8 shrink-0" />
                  <div className="font-bold text-sm text-amber-50 font-fantasy text-center">
                    {koName}
                  </div>
                </div>
                <div className="bg-amber-50 p-2.5 rounded-xl shadow-md border border-amber-300/60">
                  <QRCodeSVG value={heroUrl} size={140} bgColor="#fffbeb" fgColor="#1c1917" />
                </div>
                <a
                  href={`#/play/${sessionId}/${h.id}`}
                  target="_blank"
                  rel="noreferrer"
                  className="text-[11px] text-amber-300 hover:text-amber-200 underline text-center font-semibold"
                >
                  이 창에서 바로 열기 →
                </a>
              </div>
            );
          })}
        </div>

        <div className="rounded-xl bg-stone-950/85 border border-amber-900/40 px-3.5 py-2.5 text-xs text-stone-400 flex flex-wrap items-center justify-between gap-2">
          <span>공용 접속 주소</span>
          <a
            href={`#/play/${sessionId}`}
            target="_blank"
            rel="noreferrer"
            className="font-mono text-amber-300 hover:text-amber-200 underline"
          >
            {baseUrl}/#/play/{sessionId}
          </a>
        </div>
      </div>
    </div>
  );
};
