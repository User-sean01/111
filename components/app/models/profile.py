from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, BigInteger
from datetime import datetime

from ..core.db import Base


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False)
    username = Column(String(100), nullable=True)
    email = Column(String(255), nullable=True)
    age = Column(Integer, nullable=True)
    grade_level = Column(Integer, nullable=True)
    school = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)


