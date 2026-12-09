"""F16 — Appuntamenti: schemi Pydantic."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, model_validator


class AppointmentBase(BaseModel):
    title: str
    description: Optional[str] = None
    leadId: Optional[str] = None
    dealId: Optional[str] = None
    startTime: datetime
    endTime: datetime
    meetingType: str = "call"  # call | video | in_person
    location: Optional[str] = None
    attendees: list[str] = []
    assignedTo: str = ""
    reminderMinutesBefore: int = 30
    notes: Optional[str] = None

    @model_validator(mode="after")
    def _check_range(self) -> "AppointmentBase":
        if self.endTime <= self.startTime:
            raise ValueError("endTime deve essere successivo a startTime")
        return self


class AppointmentCreate(AppointmentBase):
    pass


class AppointmentUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    leadId: Optional[str] = None
    dealId: Optional[str] = None
    startTime: Optional[datetime] = None
    endTime: Optional[datetime] = None
    meetingType: Optional[str] = None
    location: Optional[str] = None
    attendees: Optional[list[str]] = None
    assignedTo: Optional[str] = None
    reminderMinutesBefore: Optional[int] = None
    notes: Optional[str] = None


class CompleteRequest(BaseModel):
    noShow: bool = False
