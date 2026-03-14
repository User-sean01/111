from sqlalchemy import Column, BigInteger, Integer, String, DateTime, ForeignKey, JSON
from datetime import datetime

from ..core.db import Base


class ChatHistory(Base):
    __tablename__ = "chat_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    title = Column(String(255), nullable=True)
    messages_json = Column(JSON, nullable=False)  # Serialized message list,eg：[{"role":"user|ai","type":"text|image|file","content":"...","mime_type":null|str,"created_at":iso}]
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_message_at = Column(DateTime, default=datetime.utcnow, nullable=True)
