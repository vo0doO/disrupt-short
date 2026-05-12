import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Float, Text, DateTime, ForeignKey, create_engine
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker, declarative_base, relationship
from config import DATABASE_URL

Base = declarative_base()

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(100), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="participant")
    full_name = Column(String(200), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    sessions = relationship("GameSession", back_populates="user")

class GameSession(Base):
    __tablename__ = "game_sessions"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    started_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    finished_at = Column(DateTime, nullable=True)
    current_chapter = Column(Integer, default=1)
    current_scene = Column(String(100), default="")
    status = Column(String(20), default="active")
    game_state_json = Column(Text, default='{"day": 90, "energy": 60, "water": 70, "people": 45, "morale": 50}')
    user = relationship("User", back_populates="sessions")
    actions = relationship("GameAction", back_populates="session", order_by="GameAction.timestamp")
    scores = relationship("CompetencyScore", back_populates="session")
    report = relationship("Report", back_populates="session", uselist=False)

class GameAction(Base):
    __tablename__ = "game_actions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(36), ForeignKey("game_sessions.id"), nullable=False)
    chapter = Column(Integer, nullable=False)
    scene_id = Column(String(100), nullable=False)
    choice_id = Column(String(100), nullable=False)
    choice_type = Column(String(30), nullable=False)
    scores_json = Column(Text, nullable=False)
    weight = Column(Float, default=1.0)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    time_since_event_sec = Column(Float, nullable=True)
    session = relationship("GameSession", back_populates="actions")

class CompetencyScore(Base):
    __tablename__ = "competency_scores"
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(36), ForeignKey("game_sessions.id"), nullable=False)
    competency_key = Column(String(50), nullable=False)
    raw_score = Column(Float, default=0.0)
    max_possible = Column(Float, default=0.0)
    percentage = Column(Float, default=0.0)
    level_1to5 = Column(Integer, default=1)
    session = relationship("GameSession", back_populates="scores")

class Report(Base):
    __tablename__ = "reports"
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(36), ForeignKey("game_sessions.id"), unique=True, nullable=False)
    archetype_role = Column(String(100), default="")
    summary_text = Column(Text, default="")
    competency_details_json = Column(Text, default="{}")
    llm_justifications_json = Column(Text, default="{}")
    pdf_path = Column(String(500), nullable=True)
    generated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    session = relationship("GameSession", back_populates="report")

engine = create_async_engine(DATABASE_URL, echo=False)
async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    # Seed admin
    from auth import hash_password
    async with async_session() as db:
        from sqlalchemy import select
        result = await db.execute(select(User).where(User.username == "admin"))
        if not result.scalar_one_or_none():
            admin = User(username="admin", password_hash=hash_password("admin"), role="admin", full_name="Administrator")
            db.add(admin)
            await db.commit()
