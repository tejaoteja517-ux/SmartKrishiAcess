"""
Admin web routes for Smart Krishi Access.
Strictly protected by separate admin session authentication (bcrypt + signed cookie).
Never accessible to ordinary farmer sessions.
"""

from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from admin.services import (
    add_crop_alias,
    authenticate_admin,
    create_agri_info,
    create_apmc,
    create_crop,
    create_district,
    create_faq,
    create_scheme,
    delete_agri_info,
    delete_crop_alias,
    delete_faq,
    delete_scheme,
    get_admin_dashboard_stats,
    import_prices_from_csv,
    list_crop_aliases,
    list_price_history,
    list_prices_paginated,
    register_admin,
    update_crop,
)
from config import TEMPLATES_DIR, settings
from database.db import create_database_backup
from models.crop import CropAliasInput, CropCreateInput
from models.market import APMCCreateInput, DistrictCreateInput
from models.price import PriceUpsertInput
from services.agricultural_info_service import (
    list_agricultural_info,
    list_apmcs,
    list_crops,
    list_districts,
    list_faqs,
    list_schemes,
)
from services.auth_service import (
    clear_session_cookie,
    get_current_admin,
    set_session_cookie,
)
from services.price_service import delete_crop_price, upsert_crop_price

router = APIRouter(prefix="/admin")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@router.get("", response_class=HTMLResponse)
async def admin_root(request: Request):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    return RedirectResponse(url="/admin/dashboard", status_code=303)


@router.get("/login", response_class=HTMLResponse)
async def admin_login_page(request: Request, error: Optional[str] = None):
    if get_current_admin(request):
        return RedirectResponse(url="/admin/dashboard", status_code=303)
    return templates.TemplateResponse(
        request,
        "admin_login.html",
        {"request": request, "error": error, "app_name": settings.APP_NAME},
    )


@router.post("/login")
async def admin_login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    admin = authenticate_admin(username, password)
    if not admin:
        return templates.TemplateResponse(
            request,
            "admin_login.html",
            {
                "request": request,
                "error": "Invalid username or password.",
                "app_name": settings.APP_NAME,
            },
            status_code=401,
        )
    response = RedirectResponse(url="/admin/dashboard", status_code=303)
    set_session_cookie(
        response,
        settings.SESSION_COOKIE_ADMIN,
        {"role": admin["role"], "admin_id": admin["id"], "username": admin["username"]},
    )
    return response


@router.get("/register", response_class=HTMLResponse)
async def admin_register_page(request: Request, error: Optional[str] = None):
    if get_current_admin(request):
        return RedirectResponse(url="/admin/dashboard", status_code=303)
    return templates.TemplateResponse(
        request,
        "admin_register.html",
        {
            "request": request,
            "districts": list_districts(),
            "error": error,
            "app_name": settings.APP_NAME,
        },
    )


@router.post("/register")
async def admin_register_submit(
    request: Request,
    full_name: str = Form(...),
    mobile: str = Form(...),
    district_id: int = Form(...),
    username: str = Form(...),
    password: str = Form(...),
    secret_key: str = Form(...),
):
    try:
        admin = register_admin(
            full_name=full_name,
            mobile=mobile,
            district_id=district_id,
            username=username,
            password=password,
            secret_key=secret_key,
        )
    except ValueError as exc:
        return templates.TemplateResponse(
            request,
            "admin_register.html",
            {
                "request": request,
                "districts": list_districts(),
                "error": str(exc),
                "form_full_name": full_name,
                "form_mobile": mobile,
                "form_district_id": district_id,
                "form_username": username,
                "app_name": settings.APP_NAME,
            },
            status_code=400,
        )

    response = RedirectResponse(url="/admin/dashboard", status_code=303)
    set_session_cookie(
        response,
        settings.SESSION_COOKIE_ADMIN,
        {"role": admin["role"], "admin_id": admin["id"], "username": admin["username"]},
    )
    return response


@router.get("/logout")
async def admin_logout():
    response = RedirectResponse(url="/admin/login", status_code=303)
    clear_session_cookie(response, settings.SESSION_COOKIE_ADMIN)
    return response


@router.get("/dashboard", response_class=HTMLResponse)
async def admin_dashboard(request: Request):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    stats = get_admin_dashboard_stats()
    return templates.TemplateResponse(
        request,
        "admin_dashboard.html",
        {
            "request": request,
            "admin": admin,
            "active_admin_page": "dashboard",
            "stats": stats,
            "app_name": settings.APP_NAME,
        },
    )


@router.get("/prices", response_class=HTMLResponse)
async def admin_prices_page(
    request: Request,
    search: str = Query(default=""),
    district_id: Optional[str] = Query(default=""),
    crop_id: Optional[str] = Query(default=""),
    sort_by: str = Query(default="price_date"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    msg: Optional[str] = None,
    err: Optional[str] = None,
):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)

    d_id = int(district_id) if district_id and district_id.strip() else None
    c_id = int(crop_id) if crop_id and crop_id.strip() else None

    prices_page = list_prices_paginated(
        search=search,
        district_id=d_id,
        crop_id=c_id,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=settings.DEFAULT_PAGE_SIZE,
    )
    return templates.TemplateResponse(
        request,
        "admin_prices.html",
        {
            "request": request,
            "admin": admin,
            "active_admin_page": "prices",
            "prices_page": prices_page,
            "crops": list_crops(),
            "districts": list_districts(),
            "apmcs": list_apmcs(),
            "today_iso": date.today().isoformat(),
            "search": search,
            "selected_district_id": d_id,
            "selected_crop_id": c_id,
            "sort_by": sort_by,
            "sort_dir": sort_dir,
            "msg": msg,
            "err": err,
            "app_name": settings.APP_NAME,
        },
    )


@router.post("/prices/upsert")
async def admin_upsert_price(
    request: Request,
    crop_id: int = Form(...),
    apmc_id: int = Form(...),
    min_price: float = Form(...),
    max_price: float = Form(...),
    modal_price: float = Form(...),
    unit: str = Form("Quintal"),
    price_date: str = Form(...),
    source_label: str = Form("Admin Manual Entry"),
    note: str = Form(""),
):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    try:
        validated = PriceUpsertInput(
            crop_id=crop_id,
            apmc_id=apmc_id,
            min_price=min_price,
            max_price=max_price,
            modal_price=modal_price,
            unit=unit,
            price_date=price_date,
            source_label=source_label,
            is_sample_data=False,
            note=note,
        )
        res = upsert_crop_price(
            crop_id=validated.crop_id,
            apmc_id=validated.apmc_id,
            min_price=validated.min_price,
            max_price=validated.max_price,
            modal_price=validated.modal_price,
            unit=validated.unit,
            price_date=validated.price_date,
            admin_id=admin["id"],
            source_label=validated.source_label,
            is_sample_data=False,
            note=validated.note,
        )
    except (ValidationError, ValueError) as exc:
        err_msg = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
        return RedirectResponse(url=f"/admin/prices?err={err_msg}", status_code=303)

    alert_note = f" ({res['alerts_triggered']} farmer alert(s) triggered)" if res["alerts_triggered"] else ""
    return RedirectResponse(
        url=f"/admin/prices?msg=Price {res['action']} and synchronized with assistant{alert_note}.",
        status_code=303,
    )


@router.post("/prices/{price_id}/delete")
async def admin_delete_price(request: Request, price_id: int):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    ok = delete_crop_price(price_id, admin["id"])
    if not ok:
        return RedirectResponse(url="/admin/prices?err=Record not found.", status_code=303)
    return RedirectResponse(url="/admin/prices?msg=Price record deleted and logged.", status_code=303)


@router.post("/prices/import-csv")
async def admin_import_csv(request: Request, csv_file: UploadFile = File(...)):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    if not csv_file.filename or not csv_file.filename.lower().endswith(".csv"):
        return RedirectResponse(url="/admin/prices?err=Please upload a valid .csv file.", status_code=303)
    raw_bytes = await csv_file.read()
    if len(raw_bytes) > 5 * 1024 * 1024:
        return RedirectResponse(url="/admin/prices?err=CSV exceeds 5MB limit.", status_code=303)
    try:
        csv_text = raw_bytes.decode("utf-8-sig")
        res = import_prices_from_csv(csv_text, admin["id"])
    except Exception as exc:
        return RedirectResponse(url=f"/admin/prices?err=CSV import failed: {exc}", status_code=303)

    summary = f"Imported {res['imported']} row(s)."
    if res["errors"]:
        summary += f" Skipped {len(res['errors'])} row(s): {res['errors'][0]}"
    return RedirectResponse(url=f"/admin/prices?msg={summary}", status_code=303)


@router.get("/history", response_class=HTMLResponse)
async def admin_history_page(request: Request):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    return templates.TemplateResponse(
        request,
        "admin_history.html",
        {
            "request": request,
            "admin": admin,
            "active_admin_page": "history",
            "history": list_price_history(limit=80),
            "app_name": settings.APP_NAME,
        },
    )


@router.get("/catalog", response_class=HTMLResponse)
async def admin_catalog_page(request: Request, msg: Optional[str] = None, err: Optional[str] = None):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    return templates.TemplateResponse(
        request,
        "admin_catalog.html",
        {
            "request": request,
            "admin": admin,
            "active_admin_page": "catalog",
            "crops": list_crops(),
            "aliases": list_crop_aliases(),
            "districts": list_districts(),
            "apmcs": list_apmcs(),
            "msg": msg,
            "err": err,
            "app_name": settings.APP_NAME,
        },
    )


@router.post("/crops")
async def admin_create_crop(
    request: Request,
    name_en: str = Form(...),
    name_kn: str = Form(...),
    category_en: str = Form("Vegetables"),
    category_kn: str = Form("ತರಕಾರಿಗಳು"),
    default_unit: str = Form("Quintal"),
    description_kn: str = Form(""),
    description_en: str = Form(""),
    is_popular: Optional[str] = Form(None),
):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    try:
        v = CropCreateInput(
            name_en=name_en,
            name_kn=name_kn,
            category_en=category_en,
            category_kn=category_kn,
            default_unit=default_unit,
            description_kn=description_kn,
            description_en=description_en,
            is_popular=bool(is_popular),
        )
        create_crop(
            v.name_en, v.name_kn, v.category_en, v.category_kn,
            v.default_unit, v.image_path, v.description_kn, v.description_en, v.is_popular
        )
    except Exception as exc:
        return RedirectResponse(url=f"/admin/catalog?err={exc}", status_code=303)
    return RedirectResponse(url="/admin/catalog?msg=Crop added and synced with assistant.", status_code=303)


@router.post("/crops/{crop_id}/update")
async def admin_update_crop(
    request: Request,
    crop_id: int,
    name_kn: str = Form(...),
    category_kn: str = Form(...),
    default_unit: str = Form("Quintal"),
    description_kn: str = Form(""),
    description_en: str = Form(""),
    is_popular: Optional[str] = Form(None),
):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    update_crop(crop_id, name_kn, category_kn, default_unit, description_kn, description_en, bool(is_popular))
    return RedirectResponse(url="/admin/catalog?msg=Crop updated.", status_code=303)


@router.post("/aliases")
async def admin_add_alias(
    request: Request,
    crop_id: int = Form(...),
    alias: str = Form(...),
    language: str = Form("kn"),
):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    try:
        v = CropAliasInput(crop_id=crop_id, alias=alias, language=language)
        add_crop_alias(v.crop_id, v.alias, v.language)
    except Exception as exc:
        return RedirectResponse(url=f"/admin/catalog?err={exc}", status_code=303)
    return RedirectResponse(url="/admin/catalog?msg=Alias added and synced.", status_code=303)


@router.post("/aliases/{alias_id}/delete")
async def admin_delete_alias(request: Request, alias_id: int):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    delete_crop_alias(alias_id)
    return RedirectResponse(url="/admin/catalog?msg=Alias removed.", status_code=303)


@router.post("/districts")
async def admin_add_district(
    request: Request,
    name_en: str = Form(...),
    name_kn: str = Form(...),
    code: str = Form(...),
    region: str = Form("Karnataka"),
):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    try:
        v = DistrictCreateInput(name_en=name_en, name_kn=name_kn, code=code, region=region)
        create_district(v.name_en, v.name_kn, v.code, v.region)
    except Exception as exc:
        return RedirectResponse(url=f"/admin/catalog?err={exc}", status_code=303)
    return RedirectResponse(url="/admin/catalog?msg=District added.", status_code=303)


@router.post("/apmcs")
async def admin_add_apmc(
    request: Request,
    district_id: int = Form(...),
    name_en: str = Form(...),
    name_kn: str = Form(...),
    code: str = Form(...),
    address_kn: str = Form(""),
    contact_phone: str = Form(""),
    market_hours: str = Form("06:00 AM - 02:00 PM"),
):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    try:
        v = APMCCreateInput(
            district_id=district_id, name_en=name_en, name_kn=name_kn,
            code=code, address_kn=address_kn, contact_phone=contact_phone, market_hours=market_hours
        )
        create_apmc(v.district_id, v.name_en, v.name_kn, v.code, v.address_kn, v.contact_phone, v.market_hours)
    except Exception as exc:
        return RedirectResponse(url=f"/admin/catalog?err={exc}", status_code=303)
    return RedirectResponse(url="/admin/catalog?msg=APMC market added.", status_code=303)


@router.get("/knowledge", response_class=HTMLResponse)
async def admin_knowledge_page(request: Request, msg: Optional[str] = None, err: Optional[str] = None):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    return templates.TemplateResponse(
        request,
        "admin_knowledge.html",
        {
            "request": request,
            "admin": admin,
            "active_admin_page": "knowledge",
            "crops": list_crops(),
            "guides": list_agricultural_info(),
            "faqs": list_faqs(),
            "schemes": list_schemes(active_only=False),
            "today_iso": date.today().isoformat(),
            "msg": msg,
            "err": err,
            "app_name": settings.APP_NAME,
        },
    )


@router.post("/agri-info")
async def admin_add_agri_info(
    request: Request,
    crop_id: Optional[str] = Form(""),
    category: str = Form(...),
    category_kn: str = Form(...),
    title_kn: str = Form(...),
    title_en: str = Form(...),
    summary_kn: str = Form(...),
    content_kn: str = Form(...),
    keywords: str = Form(""),
    season_kn: str = Form("ಎಲ್ಲಾ ಋತುಗಳು"),
    last_verified_date: str = Form(...),
    source_name: str = Form("Admin Verified Guide"),
):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    cid = int(crop_id) if crop_id and crop_id.strip() else None
    create_agri_info(cid, category, category_kn, title_kn, title_en, summary_kn, content_kn, keywords, season_kn, last_verified_date, source_name)
    return RedirectResponse(url="/admin/knowledge?msg=Agricultural guide added.", status_code=303)


@router.post("/agri-info/{info_id}/delete")
async def admin_delete_agri_info(request: Request, info_id: int):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    delete_agri_info(info_id)
    return RedirectResponse(url="/admin/knowledge?msg=Guide deleted.", status_code=303)


@router.post("/faqs")
async def admin_add_faq(
    request: Request,
    crop_id: Optional[str] = Form(""),
    category: str = Form("market"),
    question_kn: str = Form(...),
    question_en: str = Form(""),
    answer_kn: str = Form(...),
    keywords: str = Form(""),
    last_verified_date: str = Form(...),
    source_name: str = Form("Admin Verified FAQ"),
):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    cid = int(crop_id) if crop_id and crop_id.strip() else None
    create_faq(cid, category, question_kn, question_en, answer_kn, keywords, last_verified_date, source_name)
    return RedirectResponse(url="/admin/knowledge?msg=FAQ added.", status_code=303)


@router.post("/faqs/{faq_id}/delete")
async def admin_delete_faq(request: Request, faq_id: int):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    delete_faq(faq_id)
    return RedirectResponse(url="/admin/knowledge?msg=FAQ deleted.", status_code=303)


@router.post("/schemes")
async def admin_add_scheme(
    request: Request,
    name_kn: str = Form(...),
    name_en: str = Form(...),
    category: str = Form("subsidy"),
    description_kn: str = Form(...),
    eligibility_kn: str = Form(...),
    benefits_kn: str = Form(...),
    required_documents_kn: str = Form(...),
    application_procedure_kn: str = Form(...),
    official_source_url: str = Form(...),
    last_verified_date: str = Form(...),
):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    try:
        create_scheme(
            name_kn, name_en, category, description_kn, eligibility_kn,
            benefits_kn, required_documents_kn, application_procedure_kn,
            official_source_url, last_verified_date,
        )
    except Exception as exc:
        return RedirectResponse(url=f"/admin/knowledge?err={exc}", status_code=303)
    return RedirectResponse(url="/admin/knowledge?msg=Government scheme added.", status_code=303)


@router.post("/schemes/{scheme_id}/delete")
async def admin_delete_scheme(request: Request, scheme_id: int):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    delete_scheme(scheme_id)
    return RedirectResponse(url="/admin/knowledge?msg=Scheme deleted.", status_code=303)


@router.get("/backup")
async def admin_download_backup(request: Request):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)
    backup_file = create_database_backup()
    return FileResponse(
        path=str(backup_file),
        media_type="application/octet-stream",
        filename=backup_file.name,
    )
