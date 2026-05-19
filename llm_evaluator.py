import json, httpx, traceback
from tenacity import retry, stop_after_attempt, wait_exponential
from config import OPENROUTER_API_KEY
from scoring import COMPETENCY_NAMES, COMPETENCY_KEYS, LEVEL_NAMES

LLM_MODEL = "anthropic/claude-sonnet-4"
LLM_TIMEOUT = 30.0
LLM_MAX_TOKENS = 4096


def _log_attempt(retry_state):
    if retry_state.outcome and retry_state.outcome.failed:
        exc = retry_state.outcome.exception()
        print(f"LLM attempt {retry_state.attempt_number} failed: {exc!r}")


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(min=1, max=10),
    after=_log_attempt,
    reraise=True,
)
async def _call_openrouter(prompt: str) -> dict:
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout=LLM_TIMEOUT)) as client:
        resp = await client.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": LLM_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.5,
                "max_tokens": LLM_MAX_TOKENS,
            },
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]

        content = content.strip()
        if content.startswith("```json"):
            content = content[7:]
        elif content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]

        return json.loads(content.strip())

COMPETENCY_DESCRIPTIONS = {
    "cognitive_disruption": "Способность радикально перестраивать ментальные модели и находить нелинейные решения",
    "tech_vision": "Способность предвосхищать изменения рынка и принимать опережающие решения",
    "discovery": "Способность находить прорывные идеи через исследование реальности и проверку гипотез",
    "transformational_leadership": "Способность управлять изменениями и преодолевать сопротивление среды",
    "exec_power": "Способность превращать идеи в работающие бизнес-модели с высокой скоростью",
    "adaptive_resilience": "Способность принимать решения в неопределённости с контролируемым риском",
    "ecosystem_intelligence": "Способность создавать ценность на стыке разных индустрий",
    "self_renewal": "Способность к проактивной трансформации стиля и готовность отказаться от прошлых достижений"
}

def _build_actions_narrative(actions: list) -> str:
    """Build a rich narrative from player actions with actual choice texts."""
    lines = []
    for i, a in enumerate(actions, 1):
        chapter = a.get("chapter", "?")
        scene_title = a.get("scene_title", a.get("scene_id", "?"))
        choice_text = a.get("choice_text", a.get("choice_id", "?"))
        choice_type = a.get("choice_type", "?")
        time_sec = a.get("time_since_event_sec")
        
        time_str = ""
        if time_sec is not None:
            if time_sec < 10:
                time_str = f" [мгновенно, {time_sec:.0f}с]"
            elif time_sec < 60:
                time_str = f" [быстро, {time_sec:.0f}с]"
            elif time_sec < 180:
                time_str = f" [{time_sec:.0f}с]"
            else:
                time_str = f" [долго думал, {time_sec:.0f}с]"
        
        type_label = {"conservative": "КОНСЕРВАТИВНЫЙ", "disruptive": "ДИЗРУПТИВНЫЙ", 
                      "adaptive": "АДАПТИВНЫЙ", "bureaucratic": "БЮРОКРАТИЧЕСКИЙ"}.get(choice_type, choice_type.upper())
        
        lines.append(f"{i}. Глава {chapter}, «{scene_title}»: выбрал [{type_label}]{time_str}\n   → «{choice_text}»")
    
    return "\n".join(lines)


def _build_timing_analysis(actions: list) -> str:
    """Analyze decision timing patterns."""
    times = [a["time_since_event_sec"] for a in actions if a.get("time_since_event_sec") is not None]
    if not times:
        return "Данные о скорости решений недоступны."
    
    avg_time = sum(times) / len(times)
    fast = sum(1 for t in times if t < 30)
    slow = sum(1 for t in times if t > 300)
    fastest = min(times)
    slowest = max(times)
    
    return (f"Среднее время принятия решения: {avg_time:.0f} секунд. "
            f"Мгновенных решений (<30с): {fast}/{len(times)}. "
            f"Затянутых решений (>5мин): {slow}/{len(times)}. "
            f"Самое быстрое: {fastest:.0f}с, самое медленное: {slowest:.0f}с.")


def _build_choice_type_stats(actions: list) -> str:
    """Count choice types."""
    types = {}
    for a in actions:
        t = a.get("choice_type", "unknown")
        types[t] = types.get(t, 0) + 1
    total = len(actions)
    parts = []
    for t, count in sorted(types.items(), key=lambda x: -x[1]):
        label = {"conservative": "консервативных", "disruptive": "дизруптивных",
                 "adaptive": "адаптивных", "bureaucratic": "бюрократических"}.get(t, t)
        parts.append(f"{label}: {count}/{total} ({count*100//total}%)")
    return "; ".join(parts)


async def generate_report_text(session_id: str, scores: dict, actions: list, archetype: str) -> dict:
    """Generate a comprehensive 5-block report using LLM."""
    
    if not OPENROUTER_API_KEY:
        return _generate_fallback(scores, actions)
    
    actions_narrative = _build_actions_narrative(actions)
    timing_analysis = _build_timing_analysis(actions)
    choice_stats = _build_choice_type_stats(actions)
    
    scores_text = []
    for key in COMPETENCY_KEYS:
        s = scores.get(key, {})
        name = COMPETENCY_NAMES.get(key, key)
        desc = COMPETENCY_DESCRIPTIONS.get(key, "")
        level = s.get("level", 1)
        pct = s.get("percentage", 0)
        level_name = LEVEL_NAMES.get(level, "")
        scores_text.append(f"- {name} ({desc}): {pct:.0f}% — уровень {level}/5 «{level_name}»")
    
    prompt = f"""Ты — старший эксперт-психометрик и оценщик лидерских компетенций. 
Ты специализируешься на оценке дизрапт-потенциала топ-менеджеров (35+) крупных корпораций.

Участник прошёл постапокалиптическую симуляцию, где управлял поселением под угрозой катастрофы. 
Каждый его выбор маппирован на 8 компетенций лидера-дизраптора.

═══════════════════════════════════════════
БАЛЛЫ ПО КОМПЕТЕНЦИЯМ:
{chr(10).join(scores_text)}

═══════════════════════════════════════════
СТАТИСТИКА ВЫБОРОВ:
{choice_stats}

АНАЛИЗ СКОРОСТИ РЕШЕНИЙ:
{timing_analysis}

═══════════════════════════════════════════
ПОЛНЫЙ ЛОГ ДЕЙСТВИЙ УЧАСТНИКА (хронологически):
{actions_narrative}
═══════════════════════════════════════════

АРХЕТИП РОЛИ УЖЕ ОПРЕДЕЛЁН ФОРМУЛОЙ: «{archetype}».
Пиши summary, key_insight и все блоки в логике этой роли. В поле archetype_role верни ровно эту же строку — не выбирай и не меняй.

Сгенерируй ПОДРОБНЫЙ аналитический отчёт в формате JSON со следующими 5 блоками:

{{
  "block1_profile": {{
    "integral_score": <число 1-5, медиана по всем компетенциям>,
    "archetype_role": "<роль, например: Радикальный визионер / Системный стабилизатор / Осторожный новатор / Прагматичный трансформатор / Стратегический дизраптор>",
    "key_insight": "<ОДНА фраза, характеризующая ключевую поведенческую стратегию участника в критической ситуации>",
    "summary": "<3-4 предложения — общая характеристика дизрапт-потенциала>"
  }},
  
  "block2_competency_matrix": {{
    "<competency_key>": {{
      "score": <1-5>,
      "behavioral_indicators": "<конкретные действия из лога: что сделал / чего НЕ сделал>",
      "strengths": "<какие навыки помогли продвинуться>",
      "barriers": "<какие установки мешали принимать подрывные решения — деструкторы, красные флаги>"
    }}
  }},
  
  "block3_decision_analysis": {{
    "adaptation_speed": "<как быстро участник перестраивал стратегию после неожиданных событий — с примерами>",
    "uncertainty_handling": "<процент решений в дефиците данных vs откладывание — с конкретными эпизодами>",
    "risk_assessment": "<анализ самого рискованного решения — было ли оно оправданным или безрассудным>"
  }},
  
  "block4_business_forecast": {{
    "company_risks": "<может ли лидер проспать сдвиг или разрушить бизнес слишком ранним дизраптом>",
    "value_potential": "<в каких проектах будет наиболее эффективен: M&A, новые рынки, реструктуризация, R&D>"
  }},
  
  "block5_development_plan": {{
    "recommended_experience": "<какие типы задач взять на себя, например: возглавить убыточный стартап>",
    "intellectual_diet": "<темы, технологии, философские концепции для изучения — вне основной индустрии>",
    "mentorship": "<какой тип наставника нужен — серийный предприниматель, учёный, военный стратег и т.д.>"
  }}
}}

ВАЖНЫЕ ПРАВИЛА:
1. Все тексты на русском языке
2. Тональность — прямая, аналитическая, БЕЗ комплиментов «ради приличия»
3. В behavioral_indicators — ТОЛЬКО конкретные действия из лога, с номерами эпизодов
4. В barriers — называй реальные деструкторы: «страх каннибализации», «бюрократическая инерция», «делегирование ответственности»
5. Прогноз (block4) должен быть жёстким и честным — это для HR-директора, не для участника
6. План развития (block5) — конкретный, не общие слова
7. НЕ ИСПОЛЬЗУЙ игровую лексику, названия глав, имена персонажей (Кира, Марк, Лев, Аня, Рустам) или сюжетные отсылки (поселение, генератор, крепость, буря). Описывай ситуации КАК РЕАЛЬНЫЕ БИЗНЕС-КЕЙСЫ: «кризис критической инфраструктуры», «переговоры в условиях дефицита доверия», «выбор между поддержанием текущей модели и рискованной инновацией», «внезапное изменение внешних условий». Отчёт читают люди, не знакомые с симуляцией — он должен звучать как профессиональная поведенческая оценка.
8. НЕ НУМЕРУЙ эпизоды. Вместо «Эпизод 6: отложил исследование» пиши «При появлении нового технологического сигнала: отложил исследование». Каждое наблюдение должно начинаться с ОПИСАНИЯ ТИПА СИТУАЦИИ, а не с номера. Читатель не знает что такое «Эпизод 8» — он знает что такое «кризис ресурсов» или «переговоры под давлением».
8. Ключи компетенций в block2_competency_matrix: {", ".join(COMPETENCY_KEYS)}

Отвечай ТОЛЬКО валидным JSON. Без маркдаун-обёрток, без комментариев."""

    try:
        result = await _call_openrouter(prompt)

        # Normalize: extract summary and justifications for backward compat
        profile = result.get("block1_profile", {})
        matrix = result.get("block2_competency_matrix", {})

        justifications = {}
        for key in COMPETENCY_KEYS:
            entry = matrix.get(key, {})
            name = COMPETENCY_NAMES.get(key, key)
            parts = []
            if entry.get("behavioral_indicators"):
                parts.append(f"Поведенческие индикаторы: {entry['behavioral_indicators']}")
            if entry.get("strengths"):
                parts.append(f"Сильные стороны: {entry['strengths']}")
            if entry.get("barriers"):
                parts.append(f"Барьеры: {entry['barriers']}")
            justifications[key] = " ".join(parts) if parts else f"Уровень {matrix.get(key, {}).get('score', '?')}/5"

        return {
            "summary": profile.get("summary", ""),
            "justifications": justifications,
            "block1_profile": profile,
            "block2_competency_matrix": matrix,
            "block3_decision_analysis": result.get("block3_decision_analysis", {}),
            "block4_business_forecast": result.get("block4_business_forecast", {}),
            "block5_development_plan": result.get("block5_development_plan", {}),
            "archetype": profile.get("archetype_role", ""),
            "key_insight": profile.get("key_insight", ""),
            "integral_score": profile.get("integral_score", 3),
        }
    except Exception as e:
        print(f"LLM report generation error (all retries exhausted): {e!r}")
        traceback.print_exc()
        return _generate_fallback(scores, actions)


def _generate_fallback(scores: dict, actions: list) -> dict:
    """Fallback when LLM is unavailable."""
    justifications = {}
    for key in COMPETENCY_KEYS:
        name = COMPETENCY_NAMES.get(key, key)
        level = scores.get(key, {}).get("level", 3)
        justifications[key] = f"Участник продемонстрировал уровень {level} по компетенции «{name}»."
    
    return {
        "summary": "Отчёт сгенерирован на основе действий участника в симуляции (LLM-анализ недоступен).",
        "justifications": justifications,
        "block1_profile": {"integral_score": 3, "archetype_role": "Не определён", "key_insight": "", "summary": ""},
        "block2_competency_matrix": {},
        "block3_decision_analysis": {},
        "block4_business_forecast": {},
        "block5_development_plan": {}
    }
