from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class TaskComment(BaseModel):
    text: str
    userId: str
    createdAt: Optional[datetime] = None

class TaskBase(BaseModel):
    title: str
    description: Optional[str] = None
    type: str
    priority: str
    dueDate: datetime
    reminderAt: Optional[datetime] = None
    assignedTo: str
    dealId: Optional[str] = None

class TaskCreate(TaskBase):
    pass

class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    dueDate: Optional[datetime] = None
    completedAt: Optional[datetime] = None
    status: Optional[str] = None

class TaskResponse(TaskBase):
    id: str
    leadId: Optional[str] = None  # CRM-05: task interni senza lead
    createdBy: str
    status: str = "open"
    completedAt: Optional[datetime] = None
    comments: list[TaskComment] = []  # CRM-06: commenti sul task
    createdAt: datetime
    updatedAt: datetime
    deletedAt: Optional[datetime] = None
