export interface HealthInfo {
  status: string;
  db_backend: string;
  lan_ip: string;
}

export interface MapCell {
  x: number;
  y: number;
  water: boolean;
  exit: boolean;
  entrance: boolean;
  wild_garden: boolean;
  fire_pit: boolean;
}

export interface DiceFace {
  face: number;
  damage?: number;
  range?: number;
  surge?: number;
  shield?: number;
  miss?: boolean;
}

export interface StaticHero {
  id: string;
  name_ko: string | null;
  name_en: string;
  archetype: string;
  archetype_ko: string;
  speed: number;
  health: number;
  stamina: number;
  defense: string[];
  attributes?: {
    might: number;
    knowledge: number;
    willpower: number;
    awareness: number;
  };
  hero_ability_en?: string | null;
  hero_ability_ko?: string | null;
  heroic_feat_en?: string | null;
  heroic_feat_ko?: string | null;
}

export interface StaticClass {
  id: string;
  name_ko: string;
  name_en: string;
  archetype: string;
  archetype_ko: string;
  starting_equipment: Array<{
    id?: string;
    ref?: string;
    name_ko?: string;
    attack_type?: string;
    hands?: string;
    hands_ko?: string;
    slot?: string;
    slot_ko?: string;
    attack?: string[];
    abilities?: Array<{ text_ko?: string }>;
    surges?: Array<{ id?: string; text_ko?: string; text?: string; cost?: number }>;
    text_ko?: string;
  }>;
  starting_skills?: Array<{
    id: string;
    name_ko: string;
    name_en?: string;
    text_ko?: string;
  }>;
}

export interface StaticCatalog {
  quest: {
    id: string;
    name_ko: string;
    name_en: string;
  };
  victory: {
    heroes: { summary_ko: string };
    overlord: { summary_ko: string; value?: number };
  };
  heroes: StaticHero[];
  classes: StaticClass[];
  dice: Record<string, { name_ko: string; faces: DiceFace[] }>;
  conditions: Record<string, { id: string; name_ko: string; text_ko: string }>;
  map: {
    width: number;
    height: number;
    cells: MapCell[];
  };
}

export interface HeroState {
  id: string;
  name: string;
  class_id: string;
  position: [number, number] | null;
  speed: number;
  max_health: number;
  damage: number;
  stamina: number;
  fatigue: number;
  defense: string[];
  conditions: string[];
  knocked_out: boolean;
  equipment: string[];
  search_cards: string[];
  shop_cards: string[];
}

export interface MonsterState {
  id: string;
  group: string;
  rank: string;
  name: string;
  position: [number, number];
  cells: [number, number][];
  speed: number;
  max_health: number;
  damage: number;
  defense: string[];
  attack: string[];
  attack_type: string;
  conditions: string[];
  is_mauler: boolean;
}

export interface SearchTokenState {
  pos: [number, number];
  unique?: boolean;
}

export interface GameState {
  round: number;
  phase: "hero_turn" | "overlord_turn" | "ended";
  winner: "heroes" | "overlord" | null;
  active: string | null;
  actions_left: number;
  movement_points: number;
  attacked: boolean;
  done_heroes: string[];
  activated: string[];
  overlord_fatigue_tokens: number;
  heroes: Record<string, HeroState>;
  monsters: Record<string, MonsterState>;
  search_tokens: SearchTokenState[];
  overlord_hand: string[];
  overlord_deck: string[];
}

export interface GameEvent {
  type: string;
  text?: string;
  data?: Record<string, unknown>;
}

export interface SessionSnapshot {
  session_id: number;
  state: GameState;
  event_count: number;
  recent_events: GameEvent[];
  new_events?: GameEvent[];
  decisions?: OverlordDecision[];
}

export interface SessionListItem {
  id: number;
  quest_id: string;
  status: string;
  current_round: number;
  active_side: string;
  created_at: string;
  updated_at: string;
}

export interface OverlordDecision {
  monster_id: string;
  candidate_id: string;
  reason: string;
  dialogue: string;
  source: "heuristic" | "llm" | "fallback";
  latency_ms: number;
  retries: number;
  fallback_reason?: string | null;
}

export interface RagCitation {
  chunk_id: string;
  source_doc: string;
  source_title: string;
  page_no: number | null;
  section: string;
  label: string;
  score: number;
}

export interface RagAnswer {
  question: string;
  answer: string;
  abstained: boolean;
  abstain_reason?: string | null;
  citations: RagCitation[];
  top_score: number;
  top_dense_score: number;
  latency_ms: number;
}
