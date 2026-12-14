"""Rule Master RAG 청커 (PoC-3).

룰북(Descent 2e Rules of Play) 조항별 JSON과
검증된 정적 게임 데이터(카드·상태·영웅·직업·몬스터·First Blood 퀘스트)를
출처 메타데이터(source_doc, source_title, page_no, section)가 붙은 청크로 변환한다.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RuleChunk:
    chunk_id: str
    source_doc: str  # "rulebook" | "quest_book" | "card"
    source_title: str
    page_no: int | None
    section: str
    content: str

    def citation_label(self) -> str:
        if self.page_no is not None:
            return f"{self.source_title} p.{self.page_no} ({self.section})"
        return f"{self.source_title} ({self.section})"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "RuleChunk":
        return RuleChunk(
            chunk_id=data["chunk_id"],
            source_doc=data["source_doc"],
            source_title=data["source_title"],
            page_no=data.get("page_no"),
            section=data["section"],
            content=data["content"],
        )


def load_rulebook_chunks(rulebook_path: Path) -> list[RuleChunk]:
    """조항별로 정리된 룰북 JSON을 RuleChunk 목록으로 읽는다."""
    if not rulebook_path.exists():
        return []
    items = json.loads(rulebook_path.read_text(encoding="utf-8"))
    chunks: list[RuleChunk] = []
    for idx, item in enumerate(items, 1):
        chunks.append(
            RuleChunk(
                chunk_id=f"rulebook:{idx:03d}",
                source_doc="rulebook",
                source_title="Descent 2e Rules of Play",
                page_no=item.get("page_no"),
                section=item["section"],
                content=item["content"].strip(),
            )
        )
    return chunks


def load_faq_chunks(faq_path: Path) -> list[RuleChunk]:
    """공식 ERRATA & FAQ JSON을 RuleChunk 목록으로 읽는다."""
    if not faq_path.exists():
        return []
    items = json.loads(faq_path.read_text(encoding="utf-8"))
    chunks: list[RuleChunk] = []
    for idx, item in enumerate(items, 1):
        chunks.append(
            RuleChunk(
                chunk_id=f"faq:{idx:03d}",
                source_doc="faq",
                source_title="Descent 2e ERRATA & FAQ V1.2",
                page_no=item.get("page_no"),
                section=item["section"],
                content=item["content"].strip(),
            )
        )
    return chunks


def _fmt_name(ko: str | None, en: str | None) -> str:
    if ko and en:
        return f"{ko} ({en})"
    return ko or en or ""


def load_static_chunks(static_dir: Path) -> list[RuleChunk]:
    """backend/data/static/*.json 의 카드·상태·영웅·직업·몬스터·퀘스트 데이터를 청킹한다."""
    chunks: list[RuleChunk] = []

    # 1. 상태 카드 (conditions.json)
    cond_path = static_dir / "conditions.json"
    if cond_path.exists():
        data = json.loads(cond_path.read_text(encoding="utf-8"))
        for c in data.get("conditions", []):
            title = _fmt_name(c.get("name_ko"), c.get("name_en"))
            aliases = ", ".join(c.get("aliases") or [])
            parts = [f"상태 카드: {title}"]
            if aliases:
                parts.append(f"별칭: {aliases}")
            if c.get("text_ko"):
                parts.append(f"효과: {c['text_ko']}")
            chunks.append(
                RuleChunk(
                    chunk_id=f"card:condition:{c['id']}",
                    source_doc="card",
                    source_title=f"상태 카드 - {title}",
                    page_no=None,
                    section="상태이상",
                    content="\n".join(parts),
                )
            )

    # 2. 오버로드 기본 카드 (overlord_cards.json)
    ov_path = static_dir / "overlord_cards.json"
    if ov_path.exists():
        data = json.loads(ov_path.read_text(encoding="utf-8"))
        for c in data.get("cards", []):
            title = _fmt_name(c.get("name_ko"), c.get("name_en"))
            parts = [
                f"오버로드 카드: {title} (수량 {c.get('count', 1)}장, 종류: {c.get('type', '')})",
                f"효과: {c.get('text_ko', '')}",
            ]
            chunks.append(
                RuleChunk(
                    chunk_id=f"card:overlord:{c['id']}",
                    source_doc="card",
                    source_title=f"오버로드 카드 - {title}",
                    page_no=None,
                    section="오버로드 기본 덱",
                    content="\n".join(parts),
                )
            )

    # 3. 수색 카드 (search_cards.json)
    sc_path = static_dir / "search_cards.json"
    if sc_path.exists():
        data = json.loads(sc_path.read_text(encoding="utf-8"))
        for c in data.get("cards", []):
            title = _fmt_name(c.get("name_ko"), c.get("name_en"))
            parts = [
                f"수색 카드: {title} (수량 {c.get('count', 1)}장, 골드 {c.get('gold', 0)})",
                f"효과: {c.get('text_ko', '')}",
            ]
            chunks.append(
                RuleChunk(
                    chunk_id=f"card:search:{c['id']}",
                    source_doc="card",
                    source_title=f"수색 카드 - {title}",
                    page_no=None,
                    section="수색 덱",
                    content="\n".join(parts),
                )
            )

    # 4. 1막 상점 카드 (shop_cards_act1.json)
    shop_path = static_dir / "shop_cards_act1.json"
    if shop_path.exists():
        data = json.loads(shop_path.read_text(encoding="utf-8"))
        for c in data.get("cards", []):
            title = _fmt_name(c.get("name_ko"), c.get("name_en"))
            slot = c.get("slot_ko") or c.get("slot") or ""
            cost = c.get("cost_gold")
            attack = c.get("attack")
            defense = c.get("defense")
            text_ko = c.get("text_ko") or ""
            parts = [f"1막 상점 카드: {title} (칸: {slot}, 가격: {cost}골드)"]
            if c.get("attack_type"):
                parts.append(f"공격 종류: {c['attack_type']}, 공격 주사위: {attack}")
            if defense:
                parts.append(f"방어 주사위: {defense}")
            if text_ko:
                parts.append(f"효과: {text_ko}")
            chunks.append(
                RuleChunk(
                    chunk_id=f"card:shop_act1:{c['id']}",
                    source_doc="card",
                    source_title=f"1막 상점 카드 - {title}",
                    page_no=None,
                    section="1막 상점 아이템",
                    content="\n".join(parts),
                )
            )

    # 5. 몬스터 (monsters.json)
    mon_path = static_dir / "monsters.json"
    if mon_path.exists():
        data = json.loads(mon_path.read_text(encoding="utf-8"))
        for m in data.get("monsters", []):
            title = _fmt_name(m.get("name_ko"), m.get("name_en"))
            minion = m.get("minion") or {}
            master = m.get("master") or {}
            size = m.get("footprint") or [1, 1]
            parts = [
                f"1막 몬스터: {title} (공격 종류: {m.get('attack_type')}, 크기: {size[0]}x{size[1]})",
                f"부하(Minion): 속도 {minion.get('speed')}, 체력 {minion.get('health')}, 방어 {minion.get('defense')}, 공격 {minion.get('attack')}",
                f"두목(Master): 속도 {master.get('speed')}, 체력 {master.get('health')}, 방어 {master.get('defense')}, 공격 {master.get('attack')}",
                f"영웅 수별 무리 제한: {m.get('group_limits')}",
            ]
            for ab in m.get("abilities", []):
                parts.append(f"능력({ab.get('name_ko', '')}): {ab.get('text_ko_card') or ab.get('text_ko', '')}")
            chunks.append(
                RuleChunk(
                    chunk_id=f"card:monster:{m['id']}",
                    source_doc="card",
                    source_title=f"몬스터 카드 - {title}",
                    page_no=None,
                    section="1막 몬스터",
                    content="\n".join(parts),
                )
            )

    # 6. 영웅 (heroes.json)
    hero_path = static_dir / "heroes.json"
    if hero_path.exists():
        data = json.loads(hero_path.read_text(encoding="utf-8"))
        for h in data.get("heroes", []):
            title = _fmt_name(h.get("name_ko"), h.get("name_en"))
            ability = h.get("hero_ability") or {}
            feat = h.get("heroic_feat") or {}
            parts = [
                f"영웅: {title} (원형: {h.get('archetype_ko')}, 속도 {h.get('speed')}, 체력 {h.get('health')}, 기력 {h.get('stamina')}, 방어 {h.get('defense')})",
                f"능력치: {h.get('attributes')}",
                f"영웅 능력: {ability.get('text_ko', '')}",
                f"영웅 필살기: {feat.get('text_ko', '')}",
            ]
            chunks.append(
                RuleChunk(
                    chunk_id=f"card:hero:{h['id']}",
                    source_doc="card",
                    source_title=f"영웅 시트 - {title}",
                    page_no=None,
                    section="영웅",
                    content="\n".join(parts),
                )
            )

    # 7. 직업 시작 장비·기술 (classes.json)
    cls_path = static_dir / "classes.json"
    if cls_path.exists():
        data = json.loads(cls_path.read_text(encoding="utf-8"))
        for cl in data.get("classes", []):
            title = _fmt_name(cl.get("name_ko"), cl.get("name_en"))
            eq_names = [e.get("name_ko", "") for e in cl.get("starting_equipment", [])]
            parts = [
                f"직업: {title} (원형: {cl.get('archetype_ko')})",
                f"시작 장비: {', '.join(eq_names)}",
            ]
            for sk in cl.get("starting_skills", []):
                parts.append(
                    f"기본 기술({sk.get('name_ko', '')}): {sk.get('text_ko', '')}"
                )
            chunks.append(
                RuleChunk(
                    chunk_id=f"card:class:{cl['id']}",
                    source_doc="card",
                    source_title=f"직업 카드 - {title}",
                    page_no=None,
                    section="직업",
                    content="\n".join(parts),
                )
            )

    # 8. First Blood 퀘스트 (quests/first_blood.json)
    fb_path = static_dir / "quests" / "first_blood.json"
    if fb_path.exists():
        fb = json.loads(fb_path.read_text(encoding="utf-8"))
        vic = fb.get("victory") or {}
        rein = fb.get("reinforcements") or {}
        mauler = (fb.get("setup") or {}).get("mauler") or {}
        specials = [r.get("summary_ko", "") for r in fb.get("special_rules", [])]

        chunks.append(
            RuleChunk(
                chunk_id="quest:first_blood:victory_and_rules",
                source_doc="quest_book",
                source_title="퀘스트 가이드 - 첫 피 (First Blood)",
                page_no=3,
                section="승리 조건 · 탈출 · 지원군 · 마울러",
                content="\n".join(
                    [
                        "퀘스트: 첫 피 (First Blood) — 2~4인용 입문 퀘스트 (단일 접전).",
                        f"마울러(Mauler): 에틴 중 하나를 오버로드가 지정. 기본 체력에 영웅 1명당 +{mauler.get('extra_health_per_hero', 2)} 추가.",
                        f"특별 규칙(탈출): {' '.join(specials)}",
                        f"지원군(Reinforcements): 매 오버로드 턴 끝에 야생 정원(Wild Garden) 구역에 고블린 궁수 최대 {rein.get('count_max', 1)}마리 배치 가능 (무리 제한 준수).",
                        f"영웅 승리 조건: {(vic.get('heroes') or {}).get('summary_ko', '')}",
                        f"오버로드 승리 조건: {(vic.get('overlord') or {}).get('summary_ko', '')}",
                    ]
                ),
            )
        )

    return chunks


def build_all_chunks(
    static_dir: Path,
    rulebook_path: Path | None = None,
    faq_path: Path | None = None,
) -> list[RuleChunk]:
    """룰북, 공식 FAQ, 정적 카드·퀘스트 데이터를 합쳐 전체 RAG 청크 목록을 만든다."""
    chunks: list[RuleChunk] = []
    if rulebook_path is not None:
        chunks.extend(load_rulebook_chunks(rulebook_path))
    if faq_path is not None:
        chunks.extend(load_faq_chunks(faq_path))
    chunks.extend(load_static_chunks(static_dir))
    return chunks
