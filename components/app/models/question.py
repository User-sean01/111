from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime, LargeBinary
from datetime import datetime

from ..core.db import Base


class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False)
    generate_diagram = Column(Integer, nullable=False, default=0)
    learning_objective = Column(Text)
    question_type = Column(String(32), nullable=False)
    difficulty = Column(Integer)
    question_text = Column(Text, nullable=False)
    options_json = Column(Text)
    correct_answer = Column(Text, nullable=False)
    explanation = Column(Text)
    image_data = Column(LargeBinary)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


