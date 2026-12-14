"""backend/data/static JSON 로더. 엔진은 이 데이터만 보고 규칙을 적용한다 (수치 하드코딩 금지)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import RuleError

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "data" / "static"
ARCHETYPE_OF_CLASS_LABEL = {"warrior": "전사", "scout": "궁수", "healer": "치유사", "mage": "마법사"}


@dataclass(frozen=True)
class StaticData:
    heroes: dict[str, dict]
    classes: dict[str, dict]
    shared_equipment: dict[str, dict]
    monsters: dict[str, dict]
    lieutenants: dict[str, dict]
    conditions: dict[str, dict]
    quests: dict[str, dict]
    dice: dict[str, dict]
    overlord_cards: dict[str, dict] = field(default_factory=dict)
    search_cards: dict[str, dict] = field(default_factory=dict)
    shop_cards: dict[str, dict] = field(default_factory=dict)       # 1막 상점 카드

    # --- 카드 덱 (인스턴스 id = '<카드 id>#<번호>', 번호는 1..count)
    @staticmethod
    def _instances(cards: dict[str, dict]) -> list[str]:
        return [f"{cid}#{i}" for cid, c in cards.items() for i in range(1, c["count"] + 1)]

    def overlord_deck_ids(self) -> list[str]:
        """기본 오버로드 카드 15장의 인스턴스 id (정렬된 순서 — 섞는 것은 호출자 몫)."""
        return self._instances(self.overlord_cards)

    def search_deck_ids(self) -> list[str]:
        return self._instances(self.search_cards)

    def shop_deck_ids(self) -> list[str]:
        """1막 상점 카드 20장의 인스턴스 id."""
        return self._instances(self.shop_cards)

    @staticmethod
    def card_id(instance: str) -> str:
        return instance.split("#", 1)[0]

    def hero(self, hero_id: str) -> dict:
        if hero_id not in self.heroes:
            raise RuleError(f"알 수 없는 영웅입니다: {hero_id}")
        return self.heroes[hero_id]

    def hero_class(self, class_id: str) -> dict:
        if class_id not in self.classes:
            raise RuleError(f"알 수 없는 직업입니다: {class_id}")
        return self.classes[class_id]

    def class_items(self, class_id: str) -> dict[str, dict]:
        """직업 시작 장비(공용 장비 ref 는 shared_equipment 로 풀어서) id -> 카드."""
        out: dict[str, dict] = {}
        for it in self.hero_class(class_id)["starting_equipment"]:
            if "ref" in it:
                it = self.shared_equipment[it["ref"]]
            out[it["id"]] = it
        return out

    def class_skills(self, class_id: str) -> dict[str, dict]:
        return {s["id"]: s for s in self.hero_class(class_id)["starting_skills"]}

    def group_limit(self, group: str, hero_count: int) -> tuple[int, int]:
        """(부하 몬스터 최대 수, 두목 몬스터 최대 수) — 카드 뒷면 무리 구성."""
        if group in self.lieutenants:
            return (0, 0)
        lim = self.monsters[group]["group_limits"].get(str(hero_count))
        if lim is None:
            raise RuleError(f"{group} 의 {hero_count}명 무리 구성 데이터가 없습니다.")
        return lim["minion"], lim["master"]

    def monster_profile(self, group: str, rank: str, hero_count: int) -> dict:
        """상태에 복사할 몬스터 스냅샷(속도·체력·방어·공격·능력). 능력 id 는 '<group>.<rank>#<i>'."""
        if group in self.lieutenants:
            lt = self.lieutenants[group]
            st = lt["stats_by_hero_count"].get(str(hero_count))
            if st is None:
                raise RuleError(f"{group} 의 {hero_count}명 능력치 데이터가 없습니다.")
            src, speed, health, defense = lt, st["speed"], st["health"], st["defense"]
            attributes = lt["attributes"]
        else:
            mo = self.monsters[group]
            if rank not in ("minion", "master"):
                raise RuleError("몬스터 등급은 minion(부하 몬스터) 또는 master(두목 몬스터) 여야 합니다.")
            src = mo[rank]
            speed, health, defense = src["speed"], src["health"], src["defense"]
            attributes = None  # 부하/두목 몬스터는 능력치가 없어 시험은 자동 실패
        abilities = []
        for i, a in enumerate(src["abilities"]):
            abilities.append({"id": f"{group}.{rank}#{i}", "text": a.get("text_ko") or a["name_en"],
                              "effects": a.get("effects")})
        mo_top = self.lieutenants[group] if group in self.lieutenants else self.monsters[group]
        return {
            "group": group, "rank": "lieutenant" if group in self.lieutenants else rank,
            "name": mo_top.get("name_ko") or mo_top["name_en"],
            "speed": speed, "max_health": health, "defense": list(defense),
            "attack": list(src["attack"]) if "attack" in src else list(mo_top["attack"]),
            "attack_type": mo_top["attack_type"], "abilities": abilities, "attributes": attributes,
            # 크기: footprint 가 없으면(원문 없음) 1칸으로 처리한다 (애매 — monsters.json size_note)
            "size": mo_top.get("size"), "footprint": list(mo_top["footprint"]) if mo_top.get("footprint") else [1, 1],
        }


def _load(d: Path, name: str) -> Any:
    return json.loads((d / name).read_text(encoding="utf-8"))


def load_static(directory: Path | str | None = None) -> StaticData:
    d = Path(directory) if directory else DEFAULT_DIR
    classes = _load(d, "classes.json")
    quests = {}
    for p in sorted((d / "quests").glob("*.json")):
        q = json.loads(p.read_text(encoding="utf-8"))
        quests[q["quest"]["id"]] = q
    return StaticData(
        heroes={h["id"]: h for h in _load(d, "heroes.json")["heroes"]},
        classes={c["id"]: c for c in classes["classes"]},
        shared_equipment={s["id"]: s for s in classes["shared_equipment"]},
        monsters={m["id"]: m for m in _load(d, "monsters.json")["monsters"]},
        lieutenants={m["id"]: m for m in _load(d, "monsters.json")["lieutenants"]},
        conditions={c["id"]: c for c in _load(d, "conditions.json")["conditions"]},
        quests=quests,
        dice=_load(d, "dice.json")["dice"],
        overlord_cards={c["id"]: c for c in _load(d, "overlord_cards.json")["cards"]},
        search_cards={c["id"]: c for c in _load(d, "search_cards.json")["cards"]},
        shop_cards={c["id"]: c for c in _load(d, "shop_cards_act1.json")["cards"]},
    )
