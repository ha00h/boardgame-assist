import React from "react";
import { QRCodeSVG } from "qrcode.react";
import { Smartphone, X } from "lucide-react";
import { heroNameKo } from "../lib/gameHelpers";
import type { HeroState, StaticCatalog } from "../lib/types";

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
    <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-3xl w-full p-5 space-y-4 shadow-2xl max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="font-bold text-lg text-white flex items-center gap-2">
              <Smartphone className="w-5 h-5 text-indigo-400" /> 영웅별 모바일 합류 (모험 #{sessionId})
            </h3>
            <p className="text-xs text-slate-400">
              같은 Wi-Fi에 연결된 스마트폰으로 본인 영웅의 QR 코드를 스캔하세요.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-white"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* S1: 영웅별 개별 QR 코드 3개 */}
        <div className="grid sm:grid-cols-3 gap-3">
          {heroes.map((h) => {
            const heroUrl = `${baseUrl}/#/play/${sessionId}/${h.id}`;
            const koName = heroNameKo(catalog, h);
            return (
              <div
                key={h.id}
                className="rounded-xl bg-slate-800/80 border border-slate-700 p-3 flex flex-col items-center gap-2.5"
              >
                <div className="font-bold text-sm text-white text-center">{koName}</div>
                <div className="bg-white p-2.5 rounded-xl shadow">
                  <QRCodeSVG value={heroUrl} size={140} />
                </div>
                <a
                  href={`#/play/${sessionId}/${h.id}`}
                  target="_blank"
                  rel="noreferrer"
                  className="text-[11px] text-indigo-300 hover:text-indigo-200 underline text-center"
                >
                  이 창에서 바로 열기 →
                </a>
              </div>
            );
          })}
        </div>

        <div className="rounded-xl bg-slate-950/80 border border-slate-800 px-3 py-2 text-xs text-slate-400 flex flex-wrap items-center justify-between gap-2">
          <span>공용 접속 주소:</span>
          <a
            href={`#/play/${sessionId}`}
            target="_blank"
            rel="noreferrer"
            className="font-mono text-indigo-300 underline"
          >
            {baseUrl}/#/play/{sessionId}
          </a>
        </div>
      </div>
    </div>
  );
};
