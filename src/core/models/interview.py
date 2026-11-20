"""Interview Coach (src/jobify/interview): one prep pack per user and job, and the user's practice answers.

Both belong to the user (ON DELETE CASCADE, and the account purge clears them). Practice answers are the user's own text
and are kept so they can see their progress; they are sent to the AI provider only when the user asks for feedback.
"""

from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from .base import Base


class InterviewPrep(Base):
    __tablename__ = "interview_preps"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_interview_preps_user_job"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    pack = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class InterviewAnswer(Base):
    __tablename__ = "interview_answers"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id = Column(String(16), nullable=False)
    answer = Column(Text, nullable=False)
    result = Column(Text, nullable=False, default="{}")
    score = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
