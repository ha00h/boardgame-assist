/** 아이템 이름 해석 공용 함수.
 * 수색·상점 카드는 문자열 ID 또는 객체로 올 수 있어 한 곳에서 처리한다.
 */
export function itemIdOf(raw: unknown): string {
  if (typeof raw === "string") return raw.split("#")[0];
  const obj = raw as { id?: unknown; card_id?: unknown } | null;
  return String(obj?.id ?? obj?.card_id ?? raw ?? "").split("#")[0];
}

export function itemNameKo(raw: unknown, nameMap?: Record<string, string>): string {
  const base = itemIdOf(raw);
  return nameMap?.[base] || base.replace(/_/g, " ");
}
