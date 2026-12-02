"""Northstar BusinessOS: human-governed business operations primitives.

This module provides durable CRM, task, quotation and invoice-draft records.
It does not send messages, sign contracts, issue invoices, move money, or make
external commitments. Those actions require separately authorised integrations
and explicit human approval.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Callable
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator

from mediaos.models import now_utc


class LeadStage(str, Enum):
    NEW = "new"
    QUALIFIED = "qualified"
    PROPOSAL = "proposal"
    NEGOTIATION = "negotiation"
    WON = "won"
    LOST = "lost"


class WorkStatus(str, Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    DONE = "done"
    CANCELLED = "cancelled"


class CommercialDocumentStatus(str, Enum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    VOID = "void"


class Customer(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    company_name: str = Field(min_length=1, max_length=200)
    contact_name: str = ""
    email: str = ""
    phone: str = ""
    country: str = ""
    notes: str = ""
    created_at: datetime = Field(default_factory=now_utc)


class Lead(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    company_name: str = Field(min_length=1, max_length=200)
    contact_name: str = ""
    email: str = ""
    phone: str = ""
    country: str = ""
    source: str = ""
    need: str = ""
    estimated_value: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    stage: LeadStage = LeadStage.NEW
    next_action: str = ""
    notes: str = ""
    customer_id: UUID | None = None
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class BusinessTask(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    title: str = Field(min_length=1, max_length=240)
    description: str = ""
    status: WorkStatus = WorkStatus.OPEN
    priority: int = Field(default=3, ge=1, le=5)
    owner_role: str = "operations"
    due_date: date | None = None
    related_lead_id: UUID | None = None
    related_customer_id: UUID | None = None
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class QuoteLine(BaseModel):
    description: str = Field(min_length=1, max_length=300)
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)

    @property
    def line_total(self) -> Decimal:
        return self.quantity * self.unit_price


class QuoteDraft(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    customer_id: UUID
    lead_id: UUID | None = None
    currency: str = Field(default="USD", min_length=3, max_length=3)
    lines: list[QuoteLine] = Field(min_length=1)
    validity_days: int = Field(default=14, ge=1, le=180)
    assumptions: list[str] = Field(default_factory=list)
    exclusions: list[str] = Field(default_factory=list)
    status: CommercialDocumentStatus = CommercialDocumentStatus.DRAFT
    approval_note: str = "Draft only. Not approved, sent, accepted, or binding."
    created_at: datetime = Field(default_factory=now_utc)

    @property
    def total(self) -> Decimal:
        return sum((line.line_total for line in self.lines), Decimal("0"))


class InvoiceDraft(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    customer_id: UUID
    quote_id: UUID | None = None
    currency: str = Field(default="USD", min_length=3, max_length=3)
    lines: list[QuoteLine] = Field(min_length=1)
    due_date: date | None = None
    status: CommercialDocumentStatus = CommercialDocumentStatus.DRAFT
    approval_note: str = "Draft only. Not issued, sent, payable, or a tax invoice."
    created_at: datetime = Field(default_factory=now_utc)

    @property
    def total(self) -> Decimal:
        return sum((line.line_total for line in self.lines), Decimal("0"))


class BusinessEvent(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    entity_type: str
    entity_id: UUID
    event_type: str
    description: str
    actor: str = "system"
    created_at: datetime = Field(default_factory=now_utc)


class LeadStageChange(BaseModel):
    stage: LeadStage
    note: str = ""


def build_business_router(get_store: Callable[[], object]) -> APIRouter:
    router = APIRouter(prefix="/business", tags=["BusinessOS"])

    def store():
        return get_store()

    @router.post("/customers", response_model=Customer)
    def create_customer(record: Customer):
        return store().save("customers", record)

    @router.get("/customers", response_model=list[Customer])
    def list_customers():
        return store().list("customers")

    @router.post("/leads", response_model=Lead)
    def create_lead(record: Lead):
        saved = store().save("leads", record)
        store().save("business_events", BusinessEvent(
            entity_type="lead", entity_id=saved.id, event_type="created",
            description=f"Lead created: {saved.company_name}"))
        return saved

    @router.get("/leads", response_model=list[Lead])
    def list_leads(stage: LeadStage | None = None):
        leads = store().list("leads")
        return [lead for lead in leads if stage is None or lead.stage == stage]

    @router.get("/leads/{lead_id}", response_model=Lead)
    def get_lead(lead_id: UUID):
        lead = store().get("leads", lead_id)
        if not lead:
            raise HTTPException(status_code=404, detail="Lead not found")
        return lead

    @router.patch("/leads/{lead_id}/stage", response_model=Lead)
    def change_lead_stage(lead_id: UUID, change: LeadStageChange):
        lead = store().get("leads", lead_id)
        if not lead:
            raise HTTPException(status_code=404, detail="Lead not found")
        allowed = {
            LeadStage.NEW: {LeadStage.QUALIFIED, LeadStage.LOST},
            LeadStage.QUALIFIED: {LeadStage.PROPOSAL, LeadStage.LOST},
            LeadStage.PROPOSAL: {LeadStage.NEGOTIATION, LeadStage.WON, LeadStage.LOST},
            LeadStage.NEGOTIATION: {LeadStage.WON, LeadStage.LOST, LeadStage.PROPOSAL},
            LeadStage.WON: set(),
            LeadStage.LOST: {LeadStage.NEW},
        }
        if change.stage != lead.stage and change.stage not in allowed[lead.stage]:
            raise HTTPException(status_code=409, detail=f"Invalid lead transition: {lead.stage.value} -> {change.stage.value}")
        previous = lead.stage
        lead.stage = change.stage
        lead.updated_at = now_utc()
        store().save("leads", lead)
        store().save("business_events", BusinessEvent(
            entity_type="lead", entity_id=lead.id, event_type="stage_changed",
            description=f"{previous.value} -> {lead.stage.value}. {change.note}".strip()))
        return lead

    @router.post("/leads/{lead_id}/convert", response_model=Customer)
    def convert_lead(lead_id: UUID):
        lead = store().get("leads", lead_id)
        if not lead:
            raise HTTPException(status_code=404, detail="Lead not found")
        if lead.stage != LeadStage.WON:
            raise HTTPException(status_code=409, detail="Only a won lead can be converted to a customer")
        if lead.customer_id:
            existing = store().get("customers", lead.customer_id)
            if existing:
                return existing
        customer = Customer(company_name=lead.company_name, contact_name=lead.contact_name,
                            email=lead.email, phone=lead.phone, country=lead.country,
                            notes=f"Converted from lead {lead.id}")
        customer = store().save("customers", customer)
        lead.customer_id = customer.id
        lead.updated_at = now_utc()
        store().save("leads", lead)
        store().save("business_events", BusinessEvent(
            entity_type="customer", entity_id=customer.id, event_type="converted_from_lead",
            description=f"Converted from lead {lead.id}"))
        return customer

    @router.post("/tasks", response_model=BusinessTask)
    def create_task(record: BusinessTask):
        if record.related_lead_id and not store().exists("leads", record.related_lead_id):
            raise HTTPException(status_code=404, detail="Related lead not found")
        if record.related_customer_id and not store().exists("customers", record.related_customer_id):
            raise HTTPException(status_code=404, detail="Related customer not found")
        return store().save("business_tasks", record)

    @router.get("/tasks", response_model=list[BusinessTask])
    def list_tasks(status: WorkStatus | None = None):
        tasks = store().list("business_tasks")
        return [task for task in tasks if status is None or task.status == status]

    @router.post("/quotes", response_model=QuoteDraft)
    def create_quote(record: QuoteDraft):
        if not store().exists("customers", record.customer_id):
            raise HTTPException(status_code=404, detail="Customer not found")
        if record.lead_id and not store().exists("leads", record.lead_id):
            raise HTTPException(status_code=404, detail="Lead not found")
        if record.status != CommercialDocumentStatus.DRAFT:
            raise HTTPException(status_code=422, detail="New quotations must start as drafts")
        return store().save("quote_drafts", record)

    @router.get("/quotes", response_model=list[QuoteDraft])
    def list_quotes():
        return store().list("quote_drafts")

    @router.post("/invoices", response_model=InvoiceDraft)
    def create_invoice_draft(record: InvoiceDraft):
        if not store().exists("customers", record.customer_id):
            raise HTTPException(status_code=404, detail="Customer not found")
        if record.quote_id and not store().exists("quote_drafts", record.quote_id):
            raise HTTPException(status_code=404, detail="Related quotation not found")
        if record.status != CommercialDocumentStatus.DRAFT:
            raise HTTPException(status_code=422, detail="New invoices must start as drafts")
        return store().save("invoice_drafts", record)

    @router.get("/invoices", response_model=list[InvoiceDraft])
    def list_invoice_drafts():
        return store().list("invoice_drafts")

    @router.get("/events", response_model=list[BusinessEvent])
    def list_events():
        return store().list("business_events")

    return router
