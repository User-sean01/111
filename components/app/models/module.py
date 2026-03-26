from sqlalchemy import Column, Integer, String

from ..core.db import Base


class Module(Base):
    __tablename__ = "modules"

    id = Column(Integer, primary_key=True)
    year_level = Column(Integer, nullable=False)
    curriculum_code = Column(String(16), nullable=False)  # AC / NC
    module_name = Column(String(64), nullable=False)


