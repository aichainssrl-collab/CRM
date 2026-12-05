from pydantic import BaseModel, EmailStr
from typing import Optional, Dict, Any, Literal
from datetime import date


class FormBase(BaseModel):
    email: EmailStr
    consent_given: bool
    consent_text: str

class PlaybookFormData(FormBase):
    firstName: Optional[str] = None
    lastName: Optional[str] = None
    companyName: Optional[str] = None
    
class ContactFormData(FormBase):
    firstName: str
    lastName: str
    message: str
    companyName: Optional[str] = None
    phone: Optional[str] = None


class AssessmentFormData(FormBase):
    firstName: str
    lastName: str
    companyName: Optional[str] = None
    industry: Optional[str] = None
    aiMaturity: Optional[str] = None
    painPoints: Optional[str] = None


class BookingFormData(FormBase):
    firstName: str
    lastName: str
    companyName: Optional[str] = None
    preferredDate: date
    preferredTime: Literal["morning", "afternoon"]
