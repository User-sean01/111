from sqlalchemy import Column, Integer, String, Text, ForeignKey

from ..core.db import Base


class Concept(Base):
    __tablename__ = "concepts"

    id = Column(Integer, primary_key=True)
    concept_code = Column(String(64), unique=True, nullable=False)
    module_id = Column(Integer, ForeignKey("modules.id", ondelete="CASCADE"), nullable=False)
    topic = Column(String(255), nullable=False)
    learning_objective = Column(Text, nullable=False)


