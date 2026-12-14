export interface MapOverlayConfig {
  /** Data URL (업로드) 또는 /maps/first_blood.* (로컬 자동 로드). null이면 기본 판타지 보드 */
  imageUrl: string | null;
  /** X 오프셋 (%) */
  offsetX: number;
  /** Y 오프셋 (%) */
  offsetY: number;
  /** 가로 배율 (%) */
  scaleX: number;
  /** 세로 배율 (%) */
  scaleY: number;
  /** 이미지 불투명도 (0.2 ~ 1) */
  opacity: number;
  /** 이미지 위 격자선 표시 */
  showGrid: boolean;
  /** 좌표 (x,y) 표시 */
  showCoords: boolean;
}

export const DEFAULT_MAP_OVERLAY: MapOverlayConfig = {
  imageUrl: null,
  offsetX: 0,
  offsetY: 0,
  scaleX: 100,
  scaleY: 100,
  opacity: 0.92,
  showGrid: true,
  showCoords: false,
};

const STORAGE_KEY = "boardgame_assist_map_overlay_v1";

export function loadMapOverlay(): MapOverlayConfig {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { ...DEFAULT_MAP_OVERLAY };
    const parsed = JSON.parse(raw) as Partial<MapOverlayConfig>;
    return { ...DEFAULT_MAP_OVERLAY, ...parsed };
  } catch {
    return { ...DEFAULT_MAP_OVERLAY };
  }
}

export function saveMapOverlay(cfg: MapOverlayConfig): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(cfg));
  } catch {
    // localStorage 용량 초과 시 이미지를 제외한 정렬 설정만 저장
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...cfg, imageUrl: null }));
    } catch {
      // ignore
    }
  }
}

/**
 * 업로드된 이미지를 최대 1600px로 안전하게 리사이즈하여 Data URL 반환.
 * (localStorage 용량 초과 방지)
 */
export function fileToCompressedDataUrl(file: File, maxDim = 1600): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("이미지 파일을 읽지 못했습니다."));
    reader.onload = () => {
      const src = typeof reader.result === "string" ? reader.result : "";
      const img = new Image();
      img.onerror = () => reject(new Error("지원하지 않는 이미지 형식입니다."));
      img.onload = () => {
        const scale = Math.min(1, maxDim / Math.max(img.width, img.height));
        const w = Math.max(1, Math.round(img.width * scale));
        const h = Math.max(1, Math.round(img.height * scale));
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          resolve(src);
          return;
        }
        ctx.drawImage(img, 0, 0, w, h);
        try {
          resolve(canvas.toDataURL("image/webp", 0.88));
        } catch {
          resolve(canvas.toDataURL("image/jpeg", 0.88));
        }
      };
      img.src = src;
    };
    reader.readAsDataURL(file);
  });
}

/** frontend/public/maps/first_blood.{png,jpg,webp} 로컬 파일이 있으면 자동 탐지 */
export async function detectLocalMapImage(): Promise<string | null> {
  const candidates = [
    "/maps/first_blood.png",
    "/maps/first_blood.webp",
    "/maps/first_blood.jpg",
  ];
  for (const url of candidates) {
    try {
      const res = await fetch(url, { method: "HEAD" });
      const contentType = res.headers.get("content-type") || "";
      if (res.ok && contentType.startsWith("image/")) {
        return url;
      }
    } catch {
      // ignore
    }
  }
  return null;
}
