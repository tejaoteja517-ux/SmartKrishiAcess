"""
Farmer & public web routes and JSON APIs for Smart Krishi Access.
"""

from __future__ import annotations

import uuid
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from assistant.assistant_service import process_farmer_query
from assistant.context_manager import clear_context
from config import TEMPLATES_DIR, settings
from farmer.services import (
    get_farmer_insights,
    get_recent_conversations,
    log_farmer_activity,
    register_or_login_farmer,
    set_farmer_accessibility,
    update_farmer_district,
)
from models.farmer import FarmerLoginInput
from models.price import PriceAlertCreateInput
from services.agricultural_info_service import (
    get_crop_detail,
    list_agricultural_info,
    list_apmcs,
    list_crops,
    list_districts,
    list_faqs,
    list_policies,
    list_schemes,
)
from services.alert_service import (
    create_price_alert,
    delete_price_alert,
    get_farmer_alerts_and_notifications,
    mark_notifications_read,
)
from services.auth_service import (
    clear_session_cookie,
    get_current_farmer,
    set_session_cookie,
)
from services.comparison_service import compare_crop_across_apmcs
from services.price_service import get_crop_price_history, get_district_dashboard_summary
from voice.stt import correct_kannada_transcript, get_stt_capabilities, transcribe_wav_bytes
from voice.tts import get_tts_capabilities, synthesize_kannada_speech

router = APIRouter()
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def _session_key_for_farmer(request: Request, farmer: Optional[dict[str, Any]]) -> str:
    if farmer:
        return f"farmer:{farmer['id']}"
    anon = request.cookies.get("ska_anon_sid")
    return f"anon:{anon}" if anon else f"anon:{uuid.uuid4().hex[:12]}"


def _base_context(request: Request, farmer: Optional[dict[str, Any]], active_page: str) -> dict[str, Any]:
    unread = 0
    if farmer:
        unread = get_farmer_alerts_and_notifications(farmer["id"])["unread_count"]
    return {
        "request": request,
        "farmer": farmer,
        "active_page": active_page,
        "unread_alerts": unread,
        "app_name": settings.APP_NAME,
        "app_name_kn": settings.APP_NAME_KN,
    }


@router.get("/", response_class=HTMLResponse)
async def landing_page(request: Request):
    farmer = get_current_farmer(request)
    districts = list_districts()
    crops = list_crops()[:6]
    return templates.TemplateResponse(
        request,
        "landing.html",
        {
            **_base_context(request, farmer, "home"),
            "districts": districts,
            "popular_crops": crops,
        },
    )


@router.get("/login", response_class=HTMLResponse)
async def farmer_login_page(request: Request, error: Optional[str] = None):
    farmer = get_current_farmer(request)
    if farmer:
        return RedirectResponse(url="/dashboard", status_code=303)
    districts = list_districts()
    return templates.TemplateResponse(
        request,
        "farmer_login.html",
        {
            **_base_context(request, None, "login"),
            "districts": districts,
            "error": error,
        },
    )


@router.post("/login")
async def farmer_login_submit(
    request: Request,
    name: str = Form(...),
    mobile: str = Form(...),
    district_id: int = Form(...),
):
    districts = list_districts()
    try:
        validated = FarmerLoginInput(name=name, mobile=mobile, district_id=district_id)
        farmer = register_or_login_farmer(
            name=validated.name,
            mobile=validated.mobile,
            district_id=validated.district_id,
        )
    except (ValidationError, ValueError) as exc:
        msg = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
        return templates.TemplateResponse(
            request,
            "farmer_login.html",
            {
                **_base_context(request, None, "login"),
                "districts": districts,
                "error": msg,
                "form_name": name,
                "form_mobile": mobile,
                "form_district_id": district_id,
            },
            status_code=400,
        )

    response = RedirectResponse(url="/dashboard", status_code=303)
    set_session_cookie(
        response,
        settings.SESSION_COOKIE_FARMER,
        {"role": "farmer", "farmer_id": farmer["id"], "district_id": farmer["district_id"]},
    )
    return response


@router.get("/logout")
async def farmer_logout():
    response = RedirectResponse(url="/", status_code=303)
    clear_session_cookie(response, settings.SESSION_COOKIE_FARMER)
    return response


@router.get("/dashboard", response_class=HTMLResponse)
async def farmer_dashboard(request: Request):
    farmer = get_current_farmer(request)
    if not farmer:
        return RedirectResponse(url="/login", status_code=303)

    summary = get_district_dashboard_summary(farmer["district_id"])
    recent_chats = get_recent_conversations(farmer["id"], limit=5)
    alerts_data = get_farmer_alerts_and_notifications(farmer["id"])
    districts = list_districts()

    return templates.TemplateResponse(
        request,
        "farmer_dashboard.html",
        {
            **_base_context(request, farmer, "dashboard"),
            "summary": summary,
            "recent_chats": recent_chats,
            "notifications": alerts_data["notifications"][:4],
            "districts": districts,
        },
    )


@router.post("/farmer/district")
async def switch_farmer_district(
    request: Request,
    district_id: int = Form(...),
    next_url: str = Form("/dashboard"),
):
    farmer = get_current_farmer(request)
    if not farmer:
        return RedirectResponse(url="/login", status_code=303)
    updated = update_farmer_district(farmer["id"], district_id)
    target = next_url if next_url.startswith("/") else "/dashboard"
    response = RedirectResponse(url=target, status_code=303)
    if updated:
        set_session_cookie(
            response,
            settings.SESSION_COOKIE_FARMER,
            {"role": "farmer", "farmer_id": updated["id"], "district_id": updated["district_id"]},
        )
    return response


@router.post("/farmer/accessibility")
async def toggle_accessibility(request: Request, enabled: int = Form(...), next_url: str = Form("/assistant")):
    farmer = get_current_farmer(request)
    if farmer:
        set_farmer_accessibility(farmer["id"], bool(enabled))
    target = next_url if next_url.startswith("/") else "/assistant"
    return RedirectResponse(url=target, status_code=303)


@router.get("/assistant", response_class=HTMLResponse)
async def assistant_page(request: Request, mode: Optional[str] = None):
    farmer = get_current_farmer(request)
    if not farmer:
        return RedirectResponse(url="/login", status_code=303)

    accessibility = (mode == "accessibility") or (mode != "normal" and bool(farmer["accessibility_mode"]))
    history = list(reversed(get_recent_conversations(farmer["id"], limit=15)))
    stt_caps = get_stt_capabilities()
    tts_caps = get_tts_capabilities()

    return templates.TemplateResponse(
        request,
        "assistant.html",
        {
            **_base_context(request, farmer, "assistant"),
            "accessibility_mode": accessibility,
            "history": history,
            "stt_caps": stt_caps,
            "tts_caps": tts_caps,
        },
    )


@router.post("/api/assistant/ask")
async def api_assistant_ask(request: Request):
    farmer = get_current_farmer(request)
    body = await request.json()
    query_text = str(body.get("query", "")).strip()
    was_voice = bool(body.get("was_voice", False))
    if not query_text:
        return JSONResponse(
            {"error_kn": "ದಯವಿಟ್ಟು ಪ್ರಶ್ನೆಯನ್ನು ನಮೂದಿಸಿ (Please enter a question)."},
            status_code=400,
        )

    session_key = _session_key_for_farmer(request, farmer)
    result = process_farmer_query(
        query_text=query_text,
        session_key=session_key,
        farmer_id=farmer["id"] if farmer else None,
        farmer_default_district_id=farmer["district_id"] if farmer else None,
        was_voice=was_voice,
    )
    return JSONResponse(result)


@router.post("/api/assistant/clear")
async def api_assistant_clear(request: Request):
    farmer = get_current_farmer(request)
    session_key = _session_key_for_farmer(request, farmer)
    clear_context(session_key)
    return JSONResponse({"cleared": True})


@router.post("/api/voice/correct-transcript")
async def api_correct_transcript(request: Request):
    body = await request.json()
    raw = str(body.get("transcript", ""))
    return JSONResponse(correct_kannada_transcript(raw))


@router.post("/api/voice/stt-wav")
async def api_stt_wav(audio: UploadFile = File(...)):
    data = await audio.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Audio file too large (max 10MB).")
    return JSONResponse(transcribe_wav_bytes(data))


@router.post("/api/voice/tts")
async def api_tts_synthesize(request: Request):
    body = await request.json()
    text = str(body.get("text", ""))
    allow_online = body.get("allow_online_fallback")
    res = synthesize_kannada_speech(text, allow_online_fallback=allow_online)
    return JSONResponse(res)


@router.get("/api/voice/capabilities")
async def api_voice_capabilities():
    return JSONResponse({"stt": get_stt_capabilities(), "tts": get_tts_capabilities()})


@router.get("/compare", response_class=HTMLResponse)
async def compare_page(
    request: Request,
    crop_id: Optional[int] = Query(default=None),
    target_date: Optional[str] = Query(default=None),
):
    farmer = get_current_farmer(request)
    if not farmer:
        return RedirectResponse(url="/login", status_code=303)

    crops = list_crops()
    selected_crop_id = crop_id or (crops[0]["id"] if crops else 1)
    comparison = compare_crop_across_apmcs(crop_id=selected_crop_id, target_date=target_date or None)
    history = get_crop_price_history(crop_id=selected_crop_id, limit=16)

    log_farmer_activity(farmer["id"], "compare_crop", "crop", selected_crop_id, "")

    return templates.TemplateResponse(
        request,
        "compare.html",
        {
            **_base_context(request, farmer, "compare"),
            "crops": crops,
            "selected_crop_id": selected_crop_id,
            "target_date": target_date or "",
            "comparison": comparison,
            "history": history,
        },
    )


@router.get("/api/compare/{crop_id}")
async def api_compare_crop(crop_id: int, target_date: Optional[str] = None):
    comparison = compare_crop_across_apmcs(crop_id=crop_id, target_date=target_date or None)
    history = get_crop_price_history(crop_id=crop_id, limit=16)
    return JSONResponse({"comparison": comparison, "history": history})


@router.get("/agri-info", response_class=HTMLResponse)
async def agri_info_page(
    request: Request,
    category: str = Query(default="all"),
    crop_id: Optional[int] = Query(default=None),
    q: str = Query(default=""),
):
    farmer = get_current_farmer(request)
    if not farmer:
        return RedirectResponse(url="/login", status_code=303)

    crops = list_crops()
    guides = list_agricultural_info(category=category, crop_id=crop_id, search=q)
    faqs = list_faqs(search=q)

    categories = [
        ("all", "ಎಲ್ಲಾ ವಿಭಾಗಗಳು (All)"),
        ("cultivation", "ಬೆಳೆ ಸಾಗುವಳಿ (Cultivation)"),
        ("soil", "ಮಣ್ಣು ಸಿದ್ಧತೆ (Soil)"),
        ("irrigation", "ನೀರಾವರಿ (Irrigation)"),
        ("fertilizer", "ರಸಗೊಬ್ಬರ (Fertilizers)"),
        ("pest", "ಕೀಟ ನಿಯಂತ್ರಣ (Pests)"),
        ("disease", "ರೋಗ ತಡೆಗಟ್ಟುವಿಕೆ (Diseases)"),
        ("harvest", "ಕೊಯ್ಲು (Harvesting)"),
        ("storage", "ಸಂಗ್ರಹಣೆ (Storage)"),
        ("market_practices", "ಮಾರುಕಟ್ಟೆ ಪದ್ಧತಿ (Market Practices)"),
    ]

    return templates.TemplateResponse(
        request,
        "agri_info.html",
        {
            **_base_context(request, farmer, "agri_info"),
            "crops": crops,
            "guides": guides,
            "faqs": faqs,
            "categories": categories,
            "selected_category": category,
            "selected_crop_id": crop_id,
            "search_q": q,
        },
    )


@router.get("/crops/{crop_id}", response_class=HTMLResponse)
async def crop_detail_page(request: Request, crop_id: int):
    farmer = get_current_farmer(request)
    if not farmer:
        return RedirectResponse(url="/login", status_code=303)

    crop = get_crop_detail(crop_id)
    if not crop:
        raise HTTPException(status_code=404, detail="Crop not found")

    log_farmer_activity(farmer["id"], "view_crop", "crop", crop_id, crop["name_en"])
    comparison = compare_crop_across_apmcs(crop_id=crop_id)
    history = get_crop_price_history(crop_id=crop_id, district_id=farmer["district_id"], limit=12)

    return templates.TemplateResponse(
        request,
        "crop_detail.html",
        {
            **_base_context(request, farmer, "agri_info"),
            "crop": crop,
            "comparison": comparison,
            "history": history,
        },
    )


@router.get("/schemes", response_class=HTMLResponse)
async def schemes_page(request: Request, category: str = Query(default="all")):
    farmer = get_current_farmer(request)
    if not farmer:
        return RedirectResponse(url="/login", status_code=303)

    schemes = list_schemes(category=category, active_only=True)
    policies = list_policies(active_only=True)

    return templates.TemplateResponse(
        request,
        "schemes.html",
        {
            **_base_context(request, farmer, "schemes"),
            "schemes": schemes,
            "policies": policies,
            "selected_category": category,
        },
    )


@router.get("/alerts", response_class=HTMLResponse)
async def alerts_page(request: Request, msg: Optional[str] = None, err: Optional[str] = None):
    farmer = get_current_farmer(request)
    if not farmer:
        return RedirectResponse(url="/login", status_code=303)

    alerts_data = get_farmer_alerts_and_notifications(farmer["id"])
    insights = get_farmer_insights(farmer["id"], farmer["district_id"])
    crops = list_crops()
    districts = list_districts()
    apmcs = list_apmcs()

    return templates.TemplateResponse(
        request,
        "alerts.html",
        {
            **_base_context(request, farmer, "alerts"),
            "alerts": alerts_data["alerts"],
            "notifications": alerts_data["notifications"],
            "insights": insights,
            "crops": crops,
            "districts": districts,
            "apmcs": apmcs,
            "msg": msg,
            "err": err,
        },
    )


@router.post("/alerts")
async def create_alert_submit(
    request: Request,
    crop_id: int = Form(...),
    target_modal_price: float = Form(...),
    apmc_id: Optional[str] = Form(default=""),
    district_id: Optional[str] = Form(default=""),
):
    farmer = get_current_farmer(request)
    if not farmer:
        return RedirectResponse(url="/login", status_code=303)

    try:
        parsed_apmc = int(apmc_id) if apmc_id and apmc_id.strip() else None
        parsed_dist = int(district_id) if district_id and district_id.strip() else None
        validated = PriceAlertCreateInput(
            crop_id=crop_id,
            apmc_id=parsed_apmc,
            district_id=parsed_dist,
            target_modal_price=target_modal_price,
        )
        create_price_alert(
            farmer_id=farmer["id"],
            crop_id=validated.crop_id,
            target_modal_price=validated.target_modal_price,
            apmc_id=validated.apmc_id,
            district_id=validated.district_id,
        )
    except (ValidationError, ValueError) as exc:
        return RedirectResponse(url=f"/alerts?err={exc}", status_code=303)

    return RedirectResponse(url="/alerts?msg=ಬೆಲೆ ಎಚ್ಚರಿಕೆ ಯಶಸ್ವಿಯಾಗಿ ಸೇರಿಸಲಾಗಿದೆ.", status_code=303)


@router.post("/alerts/{alert_id}/delete")
async def delete_alert_submit(request: Request, alert_id: int):
    farmer = get_current_farmer(request)
    if not farmer:
        return RedirectResponse(url="/login", status_code=303)
    delete_price_alert(farmer["id"], alert_id)
    return RedirectResponse(url="/alerts?msg=ಎಚ್ಚರಿಕೆ ಅಳಿಸಲಾಗಿದೆ.", status_code=303)


@router.post("/alerts/mark-read")
async def mark_alerts_read_submit(request: Request):
    farmer = get_current_farmer(request)
    if not farmer:
        return RedirectResponse(url="/login", status_code=303)
    mark_notifications_read(farmer["id"])
    return RedirectResponse(url="/alerts", status_code=303)


@router.get("/profile", response_class=HTMLResponse)
async def profile_page(request: Request):
    farmer = get_current_farmer(request)
    if not farmer:
        return RedirectResponse(url="/login", status_code=303)
    districts = list_districts()
    return templates.TemplateResponse(
        request,
        "profile.html",
        {
            **_base_context(request, farmer, "profile"),
            "districts": districts,
        },
    )
