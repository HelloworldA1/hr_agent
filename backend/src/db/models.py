from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class CandidateStatus(str, Enum):
    RESUME_UNREQUEST = "resume_unrequest"
    WAITING_FOR_RESUME = "waiting_for_resume"
    RESUME_DETECTED = "resume_detected"
    RESUME_DOWNLOADED = "resume_downloaded"
    PARSED_AND_SCORED = "parsed_and_scored"
    PENDING_APPROVAL = "pending_approval"
    SCHEDULING_INTERVIEW = "scheduling_interview"
    APPROVED = "approved"
    REJECTED = "rejected"
    INTERVIEW_SCHEDULED = "interview_scheduled"
    INTERVIEW_CARD_SENT = "interview_card_sent"
    INTERVIEW_CONFIRMED = "interview_confirmed"
    ARCHIVED = "archived"
    ERROR = "error"

    @classmethod
    def terminal_statuses(cls):
        return {
            cls.INTERVIEW_CONFIRMED,
            cls.ARCHIVED,
            cls.REJECTED,
        }

    @classmethod
    def in_progress_statuses(cls):
        return {
            cls.RESUME_UNREQUEST,
            cls.WAITING_FOR_RESUME,
            cls.RESUME_DETECTED,
            cls.RESUME_DOWNLOADED,
            cls.PARSED_AND_SCORED,
            cls.PENDING_APPROVAL,
            cls.SCHEDULING_INTERVIEW,
            cls.APPROVED,
            cls.INTERVIEW_CARD_SENT,
        }


class CandidateModel(BaseModel):
    id: str
    boss_chat_name: str
    name: Optional[str] = None
    position_name: Optional[str] = None
    position_id: Optional[str] = None
    status: CandidateStatus = CandidateStatus.RESUME_UNREQUEST
    greeting_text: Optional[str] = None
    chat_history_path: Optional[str] = None
    phone: Optional[str] = None
    resume_path: Optional[str] = None
    resume_data: Optional[dict] = None
    match_score: Optional[float] = None
    match_report_path: Optional[str] = None
    recommendation: Optional[str] = None
    approval_decision: Optional[str] = None
    approval_notes: Optional[str] = None
    schedule_message: Optional[str] = None
    schedule_dialog_history: Optional[list[dict]] = None
    schedule_last_sent_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class JDPositionModel(BaseModel):
    id: str
    title: str
    department: Optional[str] = None
    location: Optional[str] = None
    salary_range: Optional[str] = None
    education_req: Optional[str] = None
    min_experience: Optional[float] = None
    max_experience: Optional[float] = None
    required_skills: Optional[list[str]] = None
    preferred_skills: Optional[list[str]] = None
    description: Optional[str] = None
    hr_name: Optional[str] = None
    auto_schedule_interview: bool = False
    interview_schedule: Optional[list[dict]] = None
    auto_reject_low_score: bool = True
    interview_mode: str = "offline"  # 'offline' | 'online'
    is_active: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class InterviewerModel(BaseModel):
    id: str
    name: str
    title: Optional[str] = None
    department: Optional[str] = None
    color: Optional[str] = "#2563EB"
    is_active: bool = True
    created_at: Optional[datetime] = None


class InterviewerAvailabilityModel(BaseModel):
    id: str
    interviewer_id: str
    date: str
    start_time: str
    end_time: str
    created_at: Optional[datetime] = None


class InterviewSlotModel(BaseModel):
    id: str
    candidate_id: str
    interviewer_id: str
    date: str
    start_time: str
    end_time: str
    status: str = "scheduled"
    notes: Optional[str] = None
    created_at: Optional[datetime] = None
