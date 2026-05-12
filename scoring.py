import json
from sqlalchemy import select, delete
from models import GameAction, CompetencyScore

COMPETENCY_KEYS = ["cognitive_disruption", "tech_vision", "discovery", "transformational_leadership", "exec_power", "adaptive_resilience", "ecosystem_intelligence", "self_renewal"]

COMPETENCY_NAMES = {
    "cognitive_disruption": "Когнитивная дизрупция",
    "tech_vision": "Технологическое визионерство",
    "discovery": "Discovery-навыки",
    "transformational_leadership": "Трансформационное лидерство",
    "exec_power": "Исполнительная мощность",
    "adaptive_resilience": "Адаптивная резильентность",
    "ecosystem_intelligence": "Экосистемный интеллект",
    "self_renewal": "Самообновление"
}

# Level 1 is the lowest band — "Требует развития" replaces the old "Нет данных"
# (which was misleading: it appeared whenever raw was negative, not only when no data existed).
LEVEL_NAMES = {1: "Требует развития", 2: "Не владеет", 3: "Ограниченный", 4: "Уверенный", 5: "Эксперт"}


def get_t_factor(time_sec):
    if time_sec is None:
        return 1.0
    if time_sec < 120:
        return 1.5
    elif time_sec > 600:
        return 0.8
    return 1.0

def percentage_to_level(pct):
    if pct >= 85: return 5
    if pct >= 65: return 4
    if pct >= 40: return 3
    if pct >= 10: return 2
    return 1


def _build_scene_choice_map(scenarios):
    """(chapter, scene_id) -> list of choice dicts {id, scores, weight} for sibling lookup."""
    m = {}
    if not scenarios:
        return m
    for ch_num, ch_data in scenarios.items():
        for scene in ch_data.get("scenes", []):
            opts = []
            for dlg in scene.get("dialogues", []):
                for c in (dlg.get("choices") or []):
                    opts.append({"id": c["id"], "scores": c.get("scores", {}), "weight": c.get("weight", 1.0)})
            m[(ch_num, scene["id"])] = opts
    return m


def _find_siblings(scene_map, chapter, scene_id, choice_id):
    """Return list of sibling choices for a given action. Falls back to chapter-wide search."""
    sibs = scene_map.get((chapter, scene_id), [])
    if any(c["id"] == choice_id for c in sibs):
        return sibs
    # Fallback: search the chapter for the scene that actually contains this choice
    for (ch, sid), opts in scene_map.items():
        if ch == chapter and any(c["id"] == choice_id for c in opts):
            return opts
    return []


async def calculate_competency_scores(session_id: str, db, scenarios=None):
    """Compute per-competency scores using min-max normalization over visited scenes.

    Score_100 = 1 + 99 * (raw - score_min) / (score_max - score_min), clamped to [1, 100].

    score_min / score_max are summed across the player's visited scenes:
        for each scene where they made a choice, take min/max of that competency's value
        across ALL options in that scene (× the chosen choice's weight × 1.5).

    A competency is flagged `no_data=True` only when score_max == score_min, i.e. no choice
    in any visited scene moved the needle on that key.
    """
    result = await db.execute(select(GameAction).where(GameAction.session_id == session_id))
    actions = result.scalars().all()

    scene_map = _build_scene_choice_map(scenarios or {})

    raw_scores = {k: 0.0 for k in COMPETENCY_KEYS}
    score_max = {k: 0.0 for k in COMPETENCY_KEYS}
    score_min = {k: 0.0 for k in COMPETENCY_KEYS}

    for action in actions:
        chosen_scores = json.loads(action.scores_json) if action.scores_json else {}
        t_factor = get_t_factor(action.time_since_event_sec)
        weight = action.weight or 1.0
        scale = weight * 1.5  # symmetric scale used for min/max envelopes

        siblings = _find_siblings(scene_map, action.chapter, action.scene_id, action.choice_id)

        for key in COMPETENCY_KEYS:
            val = chosen_scores.get(key, 0)
            if val != 0:
                raw_scores[key] += val * weight * t_factor

            if siblings:
                sib_vals = [c["scores"].get(key, 0) for c in siblings]
                mx = max(sib_vals)
                mn = min(sib_vals)
                # Only contribute to envelope if this scene actually scores the competency
                if mx != 0 or mn != 0:
                    score_max[key] += mx * scale
                    score_min[key] += mn * scale
            elif val != 0:
                # Scenario lookup failed but the action did score this competency — fall back to
                # symmetric envelope around |val| so we still get a sensible normalization.
                score_max[key] += abs(val) * scale
                score_min[key] += -abs(val) * scale

    # Inertia penalty (unchanged): sustained conservative play deflates disrupt-axis raw.
    conservative_count = sum(1 for a in actions if a.choice_type == "conservative")
    if len(actions) > 5 and conservative_count > len(actions) * 0.6:
        raw_scores["cognitive_disruption"] *= 0.8
        raw_scores["exec_power"] *= 0.85

    competency_results = {}
    score_records = []

    for key in COMPETENCY_KEYS:
        mx, mn = score_max[key], score_min[key]
        if mx == mn:
            # Competency never touched by any choice in any visited scene
            score_100 = 1
            no_data = True
        else:
            ratio = (raw_scores[key] - mn) / (mx - mn)
            score_100 = max(1, min(100, round(1 + 99 * ratio)))
            no_data = False

        level = percentage_to_level(score_100)
        competency_results[key] = {
            "raw": round(raw_scores[key], 2),
            "max": round(mx, 2),
            "min": round(mn, 2),
            "percentage": score_100,
            "level": level,
            "no_data": no_data,
            "name": COMPETENCY_NAMES[key],
        }
        score_records.append(CompetencyScore(
            session_id=session_id, competency_key=key,
            raw_score=raw_scores[key], max_possible=mx,
            percentage=score_100, level_1to5=level,
        ))

    await db.execute(delete(CompetencyScore).where(CompetencyScore.session_id == session_id))
    db.add_all(score_records)
    await db.commit()

    return competency_results


def determine_archetype(scores: dict) -> str:
    avg = sum(s["level"] for s in scores.values()) / len(scores)
    cd = scores.get("cognitive_disruption", {}).get("level", 3)
    tv = scores.get("tech_vision", {}).get("level", 3)
    ep = scores.get("exec_power", {}).get("level", 3)
    ar = scores.get("adaptive_resilience", {}).get("level", 3)
    tl = scores.get("transformational_leadership", {}).get("level", 3)

    if avg >= 4.2:
        return "Стратегический дизраптор"
    if cd >= 4 and tv >= 4:
        return "Радикальный визионер"
    if ep >= 4 and ar >= 4 and cd <= 3:
        return "Системный стабилизатор"
    if tl >= 4 and ep >= 4:
        return "Прагматичный трансформатор"
    return "Осторожный новатор"
