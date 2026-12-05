from fastapi import APIRouter, Request, HTTPException
from app.schemas.forms import PlaybookFormData, ContactFormData, AssessmentFormData, BookingFormData
from app.schemas.booking import BookingCreate
from app.services.lead_service import LeadService
from app.services.gdpr_service import log_consent
from app.services.email_service import send_welcome_email, send_sales_notification
from app.services.booking_service import find_available_slot, create_booking
from app.utils.cloud_tasks import enqueue_task
from app.limiter import limiter

router = APIRouter()


@router.post("/playbook", status_code=201)
@limiter.limit("5/minute")
async def submit_playbook(request: Request, data: PlaybookFormData):
    ip = request.client.host if request.client else "127.0.0.1"

    if not data.consent_given:
        raise HTTPException(422, "Consenso GDPR obbligatorio")

    # P10: la finalità registrata è "marketing": il testo salvato — che deve
    # essere quello mostrato all'utente — deve menzionare il marketing.
    if "marketing" not in (data.consent_text or "").lower():
        raise HTTPException(
            422,
            "Testo del consenso non coerente con la finalità registrata (marketing)",
        )

    service = LeadService()
    lead = await service.create_or_update_from_form(
        email=data.email,
        form_data=data.model_dump(),
        form_type="playbook_download",
        source="playbook",
        ip=ip,
        user_agent=request.headers.get("user-agent", ""),
    )

    await log_consent(lead["id"], "granted", "marketing", data.consent_text, ip)
    await enqueue_task("recalculate-score", {"lead_id": lead["id"]})
    await enqueue_task("send-welcome-email", {"lead_id": lead["id"], "type": "playbook"})

    return {"success": True, "download_url": "/downloads/aichain-playbook.pdf"}


@router.post("/contact", status_code=201)
@limiter.limit("5/minute")
async def submit_contact(request: Request, data: ContactFormData):
    ip = request.client.host if request.client else "127.0.0.1"

    if not data.consent_given:
        raise HTTPException(422, "Consenso GDPR obbligatorio")

    service = LeadService()
    lead = await service.create_or_update_from_form(
        email=data.email,
        form_data=data.model_dump(),
        form_type="contact",
        source="direct",
        ip=ip,
        user_agent=request.headers.get("user-agent", ""),
    )
    await log_consent(lead["id"], "granted", "service_communication", data.consent_text, ip)
    await enqueue_task("recalculate-score", {"lead_id": lead["id"]})
    await send_sales_notification(lead)

    return {"success": True}


@router.post("/assessment", status_code=201)
@limiter.limit("5/minute")
async def submit_assessment(request: Request, data: AssessmentFormData):
    """Form pubblico AI Readiness Assessment (P18)."""
    ip = request.client.host if request.client else "127.0.0.1"

    if not data.consent_given:
        raise HTTPException(422, "Consenso GDPR obbligatorio")

    service = LeadService()
    lead = await service.create_or_update_from_form(
        email=data.email,
        form_data=data.model_dump(),
        form_type="assessment",
        source="assessment",
        ip=ip,
        user_agent=request.headers.get("user-agent", ""),
    )

    # P10: finalita coerente col testo mostrato ("ricevere il report di valutazione")
    await log_consent(lead["id"], "granted", "service_communication", data.consent_text, ip)
    await enqueue_task("recalculate-score", {"lead_id": lead["id"]})
    await send_sales_notification(lead)

    return {"success": True}


@router.post("/booking", status_code=201)
@limiter.limit("5/minute")
async def submit_booking(request: Request, data: BookingFormData):
    """Form pubblico prenotazione demo: trova uno slot nella data/fascia e lo prenota (P18)."""
    ip = request.client.host if request.client else "127.0.0.1"

    if not data.consent_given:
        raise HTTPException(422, "Consenso GDPR obbligatorio")

    slot = await find_available_slot(data.preferredDate, data.preferredTime)
    if not slot:
        raise HTTPException(
            409,
            "Nessuno slot disponibile per la data e la fascia richiesta: "
            "ti contatteremo per fissare l'incontro.",
        )

    service = LeadService()
    lead = await service.create_or_update_from_form(
        email=data.email,
        form_data=data.model_dump(),
        form_type="booking_request",
        source="booking",
        ip=ip,
        user_agent=request.headers.get("user-agent", ""),
    )

    booking = await create_booking(
        BookingCreate(
            slotId=slot["id"],
            firstName=data.firstName,
            lastName=data.lastName,
            email=data.email,
            companyName=data.companyName,
            consent_given=True,
            consent_text=data.consent_text,
        ),
        lead_id=lead["id"],
    )

    await log_consent(lead["id"], "granted", "service_communication", data.consent_text, ip)
    await enqueue_task("recalculate-score", {"lead_id": lead["id"]})

    return {"success": True, "bookingId": booking["id"]}
