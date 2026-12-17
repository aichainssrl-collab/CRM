from pydantic import BaseModel, model_validator
from typing import Optional, Literal
from datetime import datetime

DealStage = Literal["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"]

class DealLineItem(BaseModel):
    productId: Optional[str] = None
    name: str
    quantity: float = 1
    unitPrice: float = 0
    billingType: Literal["one_time", "recurring"] = "one_time"

class DealBase(BaseModel):
    title: str
    value: Optional[float] = None
    probability: int = 0
    expectedClose: Optional[datetime] = None
    stage: DealStage
    product: Optional[str] = None
    notes: Optional[str] = None
    assignedTo: Optional[str] = None
    # CRM-10: righe prodotto sul deal
    items: list[DealLineItem] = []

    @model_validator(mode="before")
    @classmethod
    def _alias_expected_close_date(cls, data):
        # CRM-02: accetta expectedCloseDate come alias di expectedClose
        if isinstance(data, dict) and "expectedCloseDate" in data and "expectedClose" not in data:
            data["expectedClose"] = data.pop("expectedCloseDate")
        return data

class DealCreate(DealBase):
    pass

class DealUpdate(BaseModel):
    title: Optional[str] = None
    value: Optional[float] = None
    probability: Optional[int] = None
    expectedClose: Optional[datetime] = None
    stage: Optional[DealStage] = None
    notes: Optional[str] = None

class DealResponse(DealBase):
    id: str
    leadId: str
    createdAt: datetime
    updatedAt: datetime
    closedAt: Optional[datetime] = None
    deletedAt: Optional[datetime] = None
