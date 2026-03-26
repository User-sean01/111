from sqlalchemy import Column, Integer, String, ForeignKey, DECIMAL, DateTime, Enum

from ..core.db import Base


class UserConceptMastery(Base):
    __tablename__ = "user_concept_mastery"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    concept_id = Column(Integer, ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False)
    mastery = Column(DECIMAL(5, 4), nullable=False)
    confidence = Column(DECIMAL(5, 4))
    status = Column(String(16), nullable=False)
    last_practiced_at = Column(DateTime)


