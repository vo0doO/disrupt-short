import json, os, glob, asyncio
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import select, func, delete
from typing import Optional, Dict

from config import SCENARIOS_DIR, REPORTS_DIR, STATIC_DIR
from models import async_session, init_db, User, GameSession, GameAction, CompetencyScore, Report
from auth import hash_password, verify_password, create_access_token, get_current_user
from scoring import calculate_competency_scores, determine_archetype, COMPETENCY_KEYS, COMPETENCY_NAMES
from llm_evaluator import generate_report_text
from pdf_generator import generate_pdf

SCENARIOS = {}

def load_scenarios():
    global SCENARIOS
    for f in sorted(glob.glob(os.path.join(SCENARIOS_DIR, "chapter*.json"))):
        try:
            with open(f, "r", encoding="utf-8") as fh:
                data = json.load(fh)
                ch = data.get("chapter", 0)
                SCENARIOS[ch] = data
        except Exception as e:
            print(f"Error loading {f}: {e}")
    print(f"Loaded {len(SCENARIOS)} chapters")

def enrich_actions_with_text(actions_raw, scenarios):
    """Add choice_text and scene_title to each action from scenario JSON."""
    # Build lookup: choice_id -> {text, scene_title}
    choice_map = {}
    for ch_num, ch_data in scenarios.items():
        for scene in ch_data.get('scenes', []):
            scene_title = scene.get('title', scene.get('id', ''))
            for dlg in scene.get('dialogues', []):
                for ch in (dlg.get('choices') or []):
                    choice_map[ch['id']] = {
                        'choice_text': ch.get('text', ch['id']),
                        'scene_title': scene_title
                    }
    enriched = []
    for a in actions_raw:
        entry = dict(a)
        info = choice_map.get(a.get('choice_id', ''), {})
        entry['choice_text'] = info.get('choice_text', a.get('choice_id', '?'))
        entry['scene_title'] = info.get('scene_title', a.get('scene_id', '?'))
        enriched.append(entry)
    return enriched


# In-flight LLM report generation tasks: session_id -> Task
_report_tasks: Dict[str, asyncio.Task] = {}

async def _generate_report_for_session(session_id: str):
    """Background: compute scores, call LLM, persist Report. Owns its DB session."""
    try:
        async with async_session() as db:
            # Skip if a Report already exists (idempotency safety)
            existing = await db.execute(select(Report).where(Report.session_id == session_id))
            if existing.scalar_one_or_none():
                return
            scores = await calculate_competency_scores(session_id, db, SCENARIOS)
            archetype = determine_archetype(scores)
            actions_result = await db.execute(select(GameAction).where(GameAction.session_id == session_id))
            all_actions = [{"chapter": a.chapter, "scene_id": a.scene_id, "choice_id": a.choice_id,
                            "choice_type": a.choice_type, "time_since_event_sec": a.time_since_event_sec}
                           for a in actions_result.scalars().all()]
            all_actions = enrich_actions_with_text(all_actions, SCENARIOS)
            llm_data = await generate_report_text(session_id, scores, all_actions, archetype)
            report = Report(
                session_id=session_id,
                archetype_role=llm_data.get("archetype", archetype),
                summary_text=llm_data.get("summary", ""),
                competency_details_json=json.dumps(scores, ensure_ascii=False),
                llm_justifications_json=json.dumps(llm_data, ensure_ascii=False),
            )
            db.add(report)
            await db.commit()
    except Exception as e:
        print(f"Background report generation error for {session_id}: {e}")

def schedule_report_generation(session_id: str) -> asyncio.Task:
    """Spawn (or reuse) a background task that generates the LLM report for the session."""
    existing = _report_tasks.get(session_id)
    if existing and not existing.done():
        return existing
    task = asyncio.create_task(_generate_report_for_session(session_id))
    _report_tasks[session_id] = task
    def _cleanup(t):
        if _report_tasks.get(session_id) is t:
            _report_tasks.pop(session_id, None)
    task.add_done_callback(_cleanup)
    return task


@asynccontextmanager
async def lifespan(app):
    await init_db()
    load_scenarios()
    os.makedirs(REPORTS_DIR, exist_ok=True)
    yield

app = FastAPI(lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

# --- Pydantic models ---
class AuthRequest(BaseModel):
    username: str
    password: str
    full_name: Optional[str] = None

class ChoiceRequest(BaseModel):
    choice_id: str
    time_since_event_sec: Optional[float] = None

# --- Auth ---
@app.post("/api/auth/register")
async def register(req: AuthRequest):
    async with async_session() as db:
        existing = await db.execute(select(User).where(User.username == req.username))
        if existing.scalar_one_or_none():
            raise HTTPException(400, "Username taken")
        user = User(username=req.username, password_hash=hash_password(req.password), full_name=req.full_name or req.username)
        db.add(user)
        await db.commit()
        await db.refresh(user)
        token = create_access_token(user.id, user.role, user.username)
        return {"token": token, "user": {"id": user.id, "username": user.username, "role": user.role, "full_name": user.full_name}}

@app.post("/api/auth/login")
async def login(req: AuthRequest):
    async with async_session() as db:
        result = await db.execute(select(User).where(User.username == req.username))
        user = result.scalar_one_or_none()
        if not user or not verify_password(req.password, user.password_hash):
            raise HTTPException(401, "Invalid credentials")
        token = create_access_token(user.id, user.role, user.username)
        return {"token": token, "user": {"id": user.id, "username": user.username, "role": user.role, "full_name": user.full_name}}

@app.get("/api/auth/me")
async def me(current_user=Depends(get_current_user)):
    async with async_session() as db:
        result = await db.execute(select(User).where(User.id == current_user["id"]))
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(404, "User not found")
        # Get active session
        sess_result = await db.execute(select(GameSession).where(GameSession.user_id == user.id, GameSession.status == "active"))
        active_session = sess_result.scalar_one_or_none()
        # Get completed sessions
        comp_result = await db.execute(select(GameSession).where(GameSession.user_id == user.id, GameSession.status == "completed"))
        completed = comp_result.scalars().all()
        return {"id": user.id, "username": user.username, "role": user.role, "full_name": user.full_name,
                "active_session": active_session.id if active_session else None,
                "completed_sessions": [{"id": s.id, "finished_at": s.finished_at.isoformat() if s.finished_at else None} for s in completed]}

# --- Game ---
def get_scene(chapter, scene_id):
    ch_data = SCENARIOS.get(chapter, {})
    for scene in ch_data.get("scenes", []):
        if scene["id"] == scene_id:
            return scene
    return None

def get_first_scene_id(chapter):
    ch_data = SCENARIOS.get(chapter, {})
    scenes = ch_data.get("scenes", [])
    return scenes[0]["id"] if scenes else None

@app.post("/api/game/start")
async def start_game(current_user=Depends(get_current_user)):
    async with async_session() as db:
        # Check for active session
        result = await db.execute(select(GameSession).where(GameSession.user_id == current_user["id"], GameSession.status == "active"))
        existing = result.scalar_one_or_none()
        if existing:
            # Resume existing
            scene = get_scene(existing.current_chapter, existing.current_scene)
            return {"session_id": existing.id, "chapter": existing.current_chapter, "scene": scene,
                    "game_state": json.loads(existing.game_state_json), "resumed": True,
                    "chapter_title": SCENARIOS.get(existing.current_chapter, {}).get("title", "")}
        
        first_scene_id = get_first_scene_id(1)
        if not first_scene_id:
            raise HTTPException(500, "No scenarios loaded")
        
        session = GameSession(user_id=current_user["id"], current_chapter=1, current_scene=first_scene_id)
        db.add(session)
        await db.commit()
        await db.refresh(session)
        scene = get_scene(1, first_scene_id)
        return {"session_id": session.id, "chapter": 1, "scene": scene,
                "game_state": json.loads(session.game_state_json), "resumed": False,
                "chapter_title": SCENARIOS.get(1, {}).get("title", "")}

@app.get("/api/game/state")
async def game_state(current_user=Depends(get_current_user)):
    async with async_session() as db:
        result = await db.execute(select(GameSession).where(GameSession.user_id == current_user["id"], GameSession.status == "active"))
        session = result.scalar_one_or_none()
        if not session:
            return {"active": False}
        scene = get_scene(session.current_chapter, session.current_scene)
        total_scenes = sum(len(ch.get("scenes", [])) for ch in SCENARIOS.values())
        actions_result = await db.execute(select(func.count()).select_from(GameAction).where(GameAction.session_id == session.id))
        done_scenes = actions_result.scalar() or 0
        return {"active": True, "session_id": session.id, "chapter": session.current_chapter,
                "scene": scene, "game_state": json.loads(session.game_state_json),
                "chapter_title": SCENARIOS.get(session.current_chapter, {}).get("title", ""),
                "progress": {"done": done_scenes, "total": total_scenes},
                "total_chapters": len(SCENARIOS)}

@app.post("/api/game/choice")
async def make_choice(req: ChoiceRequest, current_user=Depends(get_current_user)):
    async with async_session() as db:
        result = await db.execute(select(GameSession).where(GameSession.user_id == current_user["id"], GameSession.status == "active"))
        session = result.scalar_one_or_none()
        if not session:
            raise HTTPException(400, "No active game session")
        
        scene = get_scene(session.current_chapter, session.current_scene)
        if not scene:
            raise HTTPException(400, "Invalid scene")
        
        # Find the choice - search current scene first, then entire chapter
        chosen = None
        found_scene_id = session.current_scene
        for dlg in scene.get("dialogues", []):
            for ch in (dlg.get("choices") or []):
                if ch["id"] == req.choice_id:
                    chosen = ch
                    break
            if chosen:
                break
        
        # Fallback: search all scenes in chapter (handles race conditions / double clicks)
        if not chosen:
            ch_data = SCENARIOS.get(session.current_chapter, {})
            for s in ch_data.get("scenes", []):
                for dlg in s.get("dialogues", []):
                    for ch in (dlg.get("choices") or []):
                        if ch["id"] == req.choice_id:
                            chosen = ch
                            found_scene_id = s["id"]
                            break
                    if chosen:
                        break
                if chosen:
                    break
        
        # Fallback 2: extract chapter from choice_id pattern (ch{N}_...) and search that chapter
        if not chosen:
            import re
            m = re.match(r'ch(\d+)_', req.choice_id)
            if m:
                source_chapter = int(m.group(1))
                if source_chapter != session.current_chapter and source_chapter in SCENARIOS:
                    ch_data2 = SCENARIOS.get(source_chapter, {})
                    for s in ch_data2.get('scenes', []):
                        for dlg in s.get('dialogues', []):
                            for ch in (dlg.get('choices') or []):
                                if ch['id'] == req.choice_id:
                                    chosen = ch
                                    found_scene_id = s['id']
                                    break
                            if chosen:
                                break
                        if chosen:
                            break
        
        if not chosen:
            raise HTTPException(400, f"Choice {req.choice_id} not found in chapter {session.current_chapter}")
        
        # Record action
        action = GameAction(
            session_id=session.id, chapter=session.current_chapter,
            scene_id=session.current_scene, choice_id=req.choice_id,
            choice_type=chosen.get("type", "neutral"),
            scores_json=json.dumps(chosen.get("scores", {})),
            weight=chosen.get("weight", 1.0),
            time_since_event_sec=req.time_since_event_sec
        )
        db.add(action)
        
        # Update game state
        game_state = json.loads(session.game_state_json)
        game_state["day"] = max(0, game_state.get("day", 90) - 3)
        if "state_effects" in chosen:
            for k, v in chosen["state_effects"].items():
                game_state[k] = game_state.get(k, 0) + v
        session.game_state_json = json.dumps(game_state)
        
        # Determine next scene
        next_scene_id = chosen.get("next_scene", "")
        consequence = chosen.get("consequence_text", "")
        
        if next_scene_id:
            next_scene = get_scene(session.current_chapter, next_scene_id)
            if next_scene:
                session.current_scene = next_scene_id
                await db.commit()
                return {"type": "scene", "scene": next_scene, "consequence": consequence,
                        "game_state": game_state, "chapter": session.current_chapter,
                        "chapter_title": SCENARIOS.get(session.current_chapter, {}).get("title", "")}
        
        # End of chapter - advance
        next_chapter = session.current_chapter + 1
        if next_chapter in SCENARIOS:
            first_id = get_first_scene_id(next_chapter)
            session.current_chapter = next_chapter
            session.current_scene = first_id
            await db.commit()
            next_scene = get_scene(next_chapter, first_id)
            return {"type": "chapter_end", "scene": next_scene, "consequence": consequence,
                    "game_state": game_state, "chapter": next_chapter,
                    "chapter_title": SCENARIOS.get(next_chapter, {}).get("title", ""),
                    "prev_chapter": session.current_chapter - 1}
        
        # Game complete
        session.status = "completed"
        session.finished_at = datetime.now(timezone.utc)
        await db.commit()
        # Generate report in background so the request returns immediately
        schedule_report_generation(session.id)
        return {"type": "game_complete", "consequence": consequence, "game_state": game_state,
                "session_id": session.id}


@app.post("/api/game/next")
async def next_scene(current_user=Depends(get_current_user)):
    """Advance to next chapter when current scene has no choices (end-of-chapter narrative)."""
    async with async_session() as db:
        result = await db.execute(select(GameSession).where(GameSession.user_id == current_user["id"], GameSession.status == "active"))
        session = result.scalar_one_or_none()
        if not session:
            raise HTTPException(400, "No active game session")
        
        # Find current scene in scenario
        ch_data = SCENARIOS.get(session.current_chapter, {})
        scenes = ch_data.get("scenes", [])
        current_idx = next((i for i, s in enumerate(scenes) if s["id"] == session.current_scene), -1)
        
        # Try next scene in current chapter
        if current_idx >= 0 and current_idx < len(scenes) - 1:
            next_scene_data = scenes[current_idx + 1]
            session.current_scene = next_scene_data["id"]
            # Update game state with events
            game_state = json.loads(session.game_state_json)
            events = next_scene_data.get("events_before", {})
            if "energy" in events: game_state["energy"] = max(0, min(100, game_state.get("energy", 60) + events["energy"]))
            if "water" in events: game_state["water"] = max(0, min(100, game_state.get("water", 70) + events["water"]))
            if "people_morale" in events: game_state["morale"] = max(0, min(100, game_state.get("morale", 50) + events["people_morale"]))
            if "day_change" in events: game_state["day"] = max(0, game_state.get("day", 90) + events["day_change"])
            session.game_state_json = json.dumps(game_state)
            await db.commit()
            return {"type": "scene", "scene": next_scene_data, "game_state": game_state,
                    "chapter": session.current_chapter,
                    "chapter_title": ch_data.get("title", "")}
        
        # End of chapter - advance to next
        next_chapter = session.current_chapter + 1
        if next_chapter in SCENARIOS:
            first_id = get_first_scene_id(next_chapter)
            session.current_chapter = next_chapter
            session.current_scene = first_id
            game_state = json.loads(session.game_state_json)
            # Apply chapter-start events
            ch_start = SCENARIOS[next_chapter].get("events_on_start", {})
            for k, v in ch_start.items():
                if k == "people_morale": game_state["morale"] = v
                elif k in ("energy", "water", "day"): game_state[k] = v
            await db.commit()
            next_scene_data = get_scene(next_chapter, first_id)
            return {"type": "chapter_end", "scene": next_scene_data, "game_state": game_state,
                    "chapter": next_chapter,
                    "chapter_title": SCENARIOS.get(next_chapter, {}).get("title", "")}
        
        # Game complete
        session.status = "completed"
        session.finished_at = datetime.now(timezone.utc)
        await db.commit()
        schedule_report_generation(session.id)
        return {"type": "game_complete", "session_id": session.id}

@app.get("/api/game/scenario/{chapter}")
async def get_scenario(chapter: int):
    if chapter not in SCENARIOS:
        raise HTTPException(404, "Chapter not found")
    return SCENARIOS[chapter]

# --- Reports ---

@app.post("/api/report/{session_id}/generate")
async def generate_report_endpoint(session_id: str, current_user=Depends(get_current_user)):
    """Generate report for a completed session on demand. Waits for any in-flight background generation."""
    async with async_session() as db:
        existing = await db.execute(select(Report).where(Report.session_id == session_id))
        if existing.scalar_one_or_none():
            return await get_report(session_id, current_user)

        sess_result = await db.execute(select(GameSession).where(GameSession.id == session_id))
        session = sess_result.scalar_one_or_none()
        if not session:
            raise HTTPException(404, "Session not found")
        if session.status != "completed":
            raise HTTPException(400, "Game not finished yet")

    # If a background task is already generating, wait for it instead of double-generating
    task = _report_tasks.get(session_id)
    if task is None:
        task = schedule_report_generation(session_id)
    try:
        await task
    except Exception as e:
        raise HTTPException(500, f"Report generation failed: {e}")
    return await get_report(session_id, current_user)

@app.get("/api/report/{session_id}")
async def get_report(session_id: str, current_user=Depends(get_current_user)):
    async with async_session() as db:
        result = await db.execute(select(Report).where(Report.session_id == session_id))
        report = result.scalar_one_or_none()
        if not report:
            raise HTTPException(404, "Report not found")
        # Check access
        sess_result = await db.execute(select(GameSession).where(GameSession.id == session_id))
        session = sess_result.scalar_one_or_none()
        if current_user["role"] not in ("admin", "methodologist") and session.user_id != current_user["id"]:
            raise HTTPException(403, "Access denied")
        # Get user info
        user_result = await db.execute(select(User).where(User.id == session.user_id))
        user = user_result.scalar_one_or_none()
        llm_data = json.loads(report.llm_justifications_json) if report.llm_justifications_json else {}
        return {
            "session_id": session_id, "archetype": report.archetype_role,
            "summary": report.summary_text,
            "scores": json.loads(report.competency_details_json) if report.competency_details_json else {},
            "justifications": llm_data.get("justifications", {}) if isinstance(llm_data, dict) else {},
            "block1_profile": llm_data.get("block1_profile", {}) if isinstance(llm_data, dict) else {},
            "block2_competency_matrix": llm_data.get("block2_competency_matrix", {}) if isinstance(llm_data, dict) else {},
            "block3_decision_analysis": llm_data.get("block3_decision_analysis", {}) if isinstance(llm_data, dict) else {},
            "block4_business_forecast": llm_data.get("block4_business_forecast", {}) if isinstance(llm_data, dict) else {},
            "block5_development_plan": llm_data.get("block5_development_plan", {}) if isinstance(llm_data, dict) else {},
            "participant_name": user.full_name if user else "Unknown",
            "date": report.generated_at.isoformat() if report.generated_at else ""
        }

@app.get("/api/report/{session_id}/pdf")
async def get_report_pdf(session_id: str):
    async with async_session() as db:
        result = await db.execute(select(Report).where(Report.session_id == session_id))
        report = result.scalar_one_or_none()
        if not report:
            raise HTTPException(404, "Report not found")
        
        sess_result = await db.execute(select(GameSession).where(GameSession.id == session_id))
        session = sess_result.scalar_one_or_none()
        user_result = await db.execute(select(User).where(User.id == session.user_id))
        user = user_result.scalar_one_or_none()
        
        pdf_path = os.path.join(REPORTS_DIR, f"{session_id}.pdf")
        if not os.path.exists(pdf_path):
            llm_j = json.loads(report.llm_justifications_json) if report.llm_justifications_json else {}
            # Get actions for heatmap
            actions_result = await db.execute(select(GameAction).where(GameAction.session_id == session_id).order_by(GameAction.timestamp))
            raw_actions = [{"chapter": a.chapter, "scene_id": a.scene_id, "choice_id": a.choice_id, "choice_type": a.choice_type, "time_since_event_sec": a.time_since_event_sec} for a in actions_result.scalars().all()]
            report_data = {
                "participant_name": user.full_name if user else "Participant",
                "date": report.generated_at.strftime("%Y-%m-%d") if report.generated_at else "",
                "archetype": report.archetype_role,
                "summary": report.summary_text,
                "scores": json.loads(report.competency_details_json) if report.competency_details_json else {},
                "justifications": llm_j if isinstance(llm_j, dict) and all(isinstance(v, str) for v in llm_j.values()) else {},
                "block1_profile": llm_j.get("block1_profile", {}) if isinstance(llm_j, dict) else {},
                "block2_competency_matrix": llm_j.get("block2_competency_matrix", {}) if isinstance(llm_j, dict) else {},
                "block3_decision_analysis": llm_j.get("block3_decision_analysis", {}) if isinstance(llm_j, dict) else {},
                "block4_business_forecast": llm_j.get("block4_business_forecast", {}) if isinstance(llm_j, dict) else {},
                "block5_development_plan": llm_j.get("block5_development_plan", {}) if isinstance(llm_j, dict) else {},
                "actions": raw_actions
            }
            generate_pdf(report_data, pdf_path)
        return FileResponse(pdf_path, media_type="application/pdf", filename=f"disrupt_report_{session_id[:8]}.pdf")

# --- Admin ---
@app.get("/api/admin/stats")
async def admin_stats(current_user=Depends(get_current_user)):
    if current_user["role"] not in ("admin", "methodologist"):
        raise HTTPException(403, "Admin access required")
    async with async_session() as db:
        total = (await db.execute(select(func.count()).select_from(GameSession))).scalar() or 0
        completed = (await db.execute(select(func.count()).select_from(GameSession).where(GameSession.status == "completed"))).scalar() or 0
        active = (await db.execute(select(func.count()).select_from(GameSession).where(GameSession.status == "active"))).scalar() or 0
        users_total = (await db.execute(select(func.count()).select_from(User).where(User.role == "participant"))).scalar() or 0
        
        # Avg scores by competency
        avg_scores = {}
        for key in COMPETENCY_KEYS:
            result = await db.execute(select(func.avg(CompetencyScore.percentage)).where(CompetencyScore.competency_key == key))
            avg_scores[key] = round(result.scalar() or 0, 1)
        
        return {"total_sessions": total, "completed": completed, "active": active,
                "total_participants": users_total, "avg_scores": avg_scores}

@app.get("/api/admin/participants")
async def admin_participants(current_user=Depends(get_current_user)):
    if current_user["role"] not in ("admin", "methodologist"):
        raise HTTPException(403, "Admin access required")
    async with async_session() as db:
        result = await db.execute(
            select(GameSession, User).join(User, GameSession.user_id == User.id)
            .where(GameSession.status == "completed").order_by(GameSession.finished_at.desc())
        )
        rows = result.all()
        participants = []
        for session, user in rows:
            scores_result = await db.execute(select(CompetencyScore).where(CompetencyScore.session_id == session.id))
            scores = {s.competency_key: {"level": s.level_1to5, "percentage": s.percentage} for s in scores_result.scalars().all()}
            report_result = await db.execute(select(Report).where(Report.session_id == session.id))
            report = report_result.scalar_one_or_none()
            participants.append({
                "session_id": session.id, "username": user.username, "full_name": user.full_name,
                "finished_at": session.finished_at.isoformat() if session.finished_at else None,
                "archetype": report.archetype_role if report else None,
                "scores": scores
            })
        return participants

@app.get("/api/admin/participant/{session_id}")
async def admin_participant_detail(session_id: str, current_user=Depends(get_current_user)):
    if current_user["role"] not in ("admin", "methodologist"):
        raise HTTPException(403, "Admin access required")
    async with async_session() as db:
        sess_result = await db.execute(select(GameSession).where(GameSession.id == session_id))
        session = sess_result.scalar_one_or_none()
        if not session:
            raise HTTPException(404, "Session not found")
        user_result = await db.execute(select(User).where(User.id == session.user_id))
        user = user_result.scalar_one_or_none()
        report_result = await db.execute(select(Report).where(Report.session_id == session_id))
        report = report_result.scalar_one_or_none()
        return {
            "session_id": session_id, "username": user.username if user else "",
            "full_name": user.full_name if user else "",
            "started_at": session.started_at.isoformat() if session.started_at else None,
            "finished_at": session.finished_at.isoformat() if session.finished_at else None,
            "report": {
                "archetype": report.archetype_role if report else None,
                "summary": report.summary_text if report else None,
                "scores": json.loads(report.competency_details_json) if report and report.competency_details_json else {},
                "justifications": json.loads(report.llm_justifications_json) if report and report.llm_justifications_json else {}
            }
        }

@app.get("/api/admin/participant/{session_id}/logs")
async def admin_participant_logs(session_id: str, current_user=Depends(get_current_user)):
    if current_user["role"] not in ("admin", "methodologist"):
        raise HTTPException(403, "Admin access required")
    async with async_session() as db:
        result = await db.execute(select(GameAction).where(GameAction.session_id == session_id).order_by(GameAction.timestamp))
        actions = result.scalars().all()
        return [{"id": a.id, "chapter": a.chapter, "scene_id": a.scene_id, "choice_id": a.choice_id,
                 "choice_type": a.choice_type, "scores": json.loads(a.scores_json) if a.scores_json else {},
                 "weight": a.weight, "timestamp": a.timestamp.isoformat() if a.timestamp else None,
                 "time_since_event_sec": a.time_since_event_sec} for a in actions]

# --- Static files ---
app.mount("/css", StaticFiles(directory=os.path.join(STATIC_DIR, "css")), name="css")
app.mount("/js", StaticFiles(directory=os.path.join(STATIC_DIR, "js")), name="js")
app.mount("/img", StaticFiles(directory=os.path.join(STATIC_DIR, "img")), name="img")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/")
async def root():
    index_path = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return HTMLResponse("<h1>Disrupt Simulation</h1><p>Frontend not yet deployed.</p>")

@app.post("/api/game/reset")
async def reset_game(current_user=Depends(get_current_user)):
    async with async_session() as db:
        result = await db.execute(select(GameSession).where(
            GameSession.user_id == current_user["id"],
            GameSession.status.in_(["active", "completed"])
        ))
        sessions = result.scalars().all()
        for s in sessions:
            s.status = "abandoned"
        await db.commit()
        return {"ok": True, "abandoned": len(sessions)}
