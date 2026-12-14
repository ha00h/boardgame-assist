import React from "react";
import { QRCodeSVG } from "qrcode.react";
import { X } from "lucide-react";
import type { HeroState } from "../lib/types";

interface QrJoinModalProps {
  sessionId: number;
  lanIp: string;
  heroes: HeroState[];
  onClose: () => void;
}

export const QrJoinModal: React.FC<QrJoinModalProps> = ({
  sessionId,
  lanIp,
  heroes,
  onClose,
}) => {
  const port = window.location.port ? `:${window.location.port}` : "";
  const baseUrl = `${window.location.protocol}//${lanIp}${port}`;
  const playUrl = `${baseUrl}/#/play/${sessionId}`;

  return (
    <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-md w-full p-5 space-y-4 shadow-2xl">
        <div className="flex items-center justify-between">
          <h3 className="font-bold text-base text-white">플레이어 QR 접속 (세션 #{sessionId})</h3>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-lg hover:bg-slate-800 text-slate-400"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex flex-col items-center gap-3 bg-white p-4 rounded-xl">
          <QRCodeSVG value={playUrl} size={184} />
          <a
            href={playUrl}
            target="_blank"
            rel="noreferrer"
            className="text-xs font-mono text-indigo-700 underline break-all text-center"
          >
            {playUrl}
          </a>
        </div>

        <div className="space-y-1.5">
          <div className="text-xs text-slate-400">영웅별 바로 접속 링크 (같은 Wi-Fi):</div>
          <div className="grid grid-cols-1 gap-1.5">
            {heroes.map((h) => {
              const url = `${baseUrl}/#/play/${sessionId}/${h.id}`;
              return (
                <a
                  key={h.id}
                  href={`#/play/${sessionId}/${h.id}`}
                  target="_blank"
                  rel="noreferrer"
                  className="flex items-center justify-between px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs"
                >
                  <span className="font-semibold text-white">{h.name}</span>
                  <span className="text-indigo-300 font-mono truncate max-w-[200px]">
                    /play/{sessionId}/{h.id}
                  </span>
                </a>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};
