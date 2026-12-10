"""业务模型：Lead / PracticeSession / PracticeQuestion / PracticeAnswer / ConversationMessage。"""

from shared.infrastructure.db.base import Base


class Lead(Base):
    ...


class PracticeSession(Base):
    ...


class PracticeQuestion(Base):
    ...


class PracticeAnswer(Base):
    ...


class ConversationMessage(Base):
    ...
