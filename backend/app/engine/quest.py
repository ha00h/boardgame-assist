"""퀘스트 JSON -> 엔진이 쓰는 규칙 값. 값이 null 이면 해당 규칙은 꺼진다(스텁)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class QuestRules:
    quest_id: str
    required_groups: tuple[str, ...] = ()
    spawn_regions: dict[str, str] = field(default_factory=dict)   # 무리 -> 시작 구역 id
    entrance_region: str | None = None
    mauler_group: str | None = None
    mauler_extra_health_per_hero: int | None = None
    escape_groups: tuple[str, ...] = ()
    escape_tokens_delta: int | None = None
    overlord_tokens_to_win: int | None = None
    reinforce_group: str | None = None
    reinforce_region: str | None = None
    reinforce_max: int | None = None
    hero_min: int = 2
    hero_max: int = 4
    overlord_policy: dict = field(default_factory=dict)

    @staticmethod
    def from_json(data: dict) -> "QuestRules":
        q = data["quest"]
        setup = data.get("setup", {})
        mauler = setup.get("mauler") or {}
        esc = (data.get("special_rules") or [{}])[0]
        rein = data.get("reinforcements") or {}
        over = (data.get("victory") or {}).get("overlord") or {}
        return QuestRules(
            quest_id=q["id"],
            required_groups=tuple(g["group"] for g in data["monsters"]["required_groups"]),
            spawn_regions={m["group"]: m["region_id"] for m in setup.get("monsters", [])},
            entrance_region="entrance" if (setup.get("heroes", {}).get("placement", {}).get("tile_role") == "entrance") else None,
            mauler_group=mauler.get("group"),
            mauler_extra_health_per_hero=mauler.get("extra_health_per_hero"),
            escape_groups=tuple(esc.get("groups") or ()),
            escape_tokens_delta=(esc.get("effect") or {}).get("overlord_fatigue_tokens_delta"),
            overlord_tokens_to_win=over.get("value") if over.get("condition") == "overlord_fatigue_tokens_at_least" else None,
            reinforce_group=rein.get("group"),
            reinforce_region=rein.get("region_id"),
            reinforce_max=rein.get("count_max"),
            hero_min=q["hero_count"]["min"],
            hero_max=q["hero_count"]["max"],
            overlord_policy=data.get("overlord_policy") or {},
        )
