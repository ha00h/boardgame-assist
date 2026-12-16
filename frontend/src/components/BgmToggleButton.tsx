import React, { useEffect, useState } from "react";
import { Music, VolumeX } from "lucide-react";
import { isBgmEnabled, subscribeBgm, toggleBgm } from "../lib/bgm";

interface BgmToggleButtonProps {
  compact?: boolean;
}

export const BgmToggleButton: React.FC<BgmToggleButtonProps> = ({ compact = false }) => {
  const [enabled, setEnabled] = useState<boolean>(() => isBgmEnabled());

  useEffect(() => subscribeBgm(setEnabled), []);

  return (
    <button
      type="button"
      onClick={() => toggleBgm()}
      title={enabled ? "배경음악 끄기" : "배경음악 켜기"}
      className={`rounded-lg border font-semibold flex items-center gap-1 transition ${
        compact ? "px-2 py-1 text-[11px]" : "px-2.5 py-1.5 text-xs"
      } ${
        enabled
          ? "bg-amber-950/80 hover:bg-amber-900 border-amber-500/60 text-amber-100"
          : "bg-stone-900/90 hover:bg-stone-800 border-stone-700 text-stone-400"
      }`}
    >
      {enabled ? (
        <Music className="w-3.5 h-3.5 text-amber-300" />
      ) : (
        <VolumeX className="w-3.5 h-3.5 text-stone-400" />
      )}
      {enabled ? "음악 켜짐" : "음악 꺼짐"}
    </button>
  );
};
