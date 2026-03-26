from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime, BigInteger
from datetime import datetime

from ..core.db import Base


class PracticeHistory(Base):
    __tablename__ = "practice_history"

    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    module_id = Column(BigInteger, ForeignKey("modules.id", ondelete="SET NULL"), nullable=True)

    worksheet_id = Column(String(128))
    curriculum = Column(String(8))  # 'AC' | 'NC'
    year = Column(Integer)

    correct_count = Column(Integer, nullable=False, default=0)
    total_count = Column(Integer, nullable=False, default=0)
    score_percentage = Column(Integer, nullable=False, default=0)
    time_ms = Column(BigInteger)  # Optional duration (in milliseconds) for completing this practice

    # Store detailed results as a JSON-encoded string
    # (e.g. questions, user answers, correctness, explanations, etc.)
    result_json = Column(Text)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

