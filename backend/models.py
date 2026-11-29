import re
from datetime import date
from typing import ClassVar, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


def _opts(*pairs):
    return [{"value": v, "label": label} for v, label in pairs]


META = {
    "partner_categories": _opts(
        ("cpa", "CPA"), ("bookkeeper", "Bookkeeper"), ("credit_union", "Credit Union"), ("bank", "Bank / Banker"),
        ("insurance_agent", "Insurance Agent"), ("business_consultant", "Business Consultant"),
        ("attorney", "Attorney"), ("financial_advisor", "Financial Advisor"), ("other", "Other")),
    "relationship_statuses": _opts(
        ("new", "New"), ("researching", "Researching"), ("contacted", "Contacted"),
        ("in_conversation", "In Conversation"), ("meeting_scheduled", "Meeting Scheduled"),
        ("active_partner", "Active Partner"), ("dormant", "Dormant"), ("not_a_fit", "Not a Fit")),
    "company_statuses": _opts(
        ("new", "New"), ("researching", "Researching"), ("contacted", "Contacted"),
        ("in_conversation", "In Conversation"), ("qualified", "Qualified"), ("active_client", "Active Client"),
        ("dormant", "Dormant"), ("not_a_fit", "Not a Fit")),
    "segments": _opts(("trades", "Trades / Welding / Industrial"), ("general", "General Small Business")),
    "deal_stages": _opts(
        ("lead", "Lead"), ("qualifying", "Qualifying"), ("docs_requested", "Docs Requested"),
        ("docs_received", "Docs Received"), ("submitted", "Submitted"), ("approved", "Approved"),
        ("funded", "Funded"), ("declined", "Declined"), ("withdrawn", "Withdrawn")),
    "product_types": _opts(
        ("term_loan", "Term Loan"), ("sba_loan", "SBA Loan"), ("equipment_financing", "Equipment Financing"),
        ("line_of_credit", "Line of Credit"), ("working_capital", "Working Capital"),
        ("invoice_factoring", "Invoice Factoring"), ("commercial_real_estate", "Commercial Real Estate"),
        ("revenue_based", "Revenue-Based Financing"), ("other", "Other")),
    "submission_types": _opts(("lender", "Direct to lender"), ("broker", "Through broker / ISO")),
    "commission_statuses": _opts(("none", "Not set"), ("expected", "Expected"), ("invoiced", "Invoiced"),
                                 ("paid", "Paid")),
    "activity_kinds": _opts(("call", "Call"), ("email", "Email"), ("meeting", "Meeting"), ("text", "Text"),
                            ("linkedin", "LinkedIn"), ("note", "Note"), ("other", "Other")),
    "task_priorities": _opts(("low", "Low"), ("normal", "Normal"), ("high", "High")),
}

CLOSED_STAGES = {"funded", "declined", "withdrawn"}
URL_RE = re.compile(r"^https?://[^\s/$.?#][^\s]*$", re.I)
PHONE_RE = re.compile(r"^[0-9+().\-\s xextEXT#]{7,40}$")


def values(key: str) -> list:
    return [o["value"] for o in META[key]]


def _fix_url(v):
    if v and not re.match(r"^https?://", v, re.I):
        v = "https://" + v
    if v and not URL_RE.match(v):
        raise ValueError("must be a valid web address")
    return v


class Base(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)
    CHOICES: ClassVar[dict] = {}
    DEFAULTS: ClassVar[dict] = {}

    notes: Optional[str] = Field(None, max_length=20000)
    source_urls: List[str] = Field(default_factory=list, max_length=50)
    next_action: Optional[str] = Field(None, max_length=500)
    next_action_due: Optional[date] = None
    tags: List[str] = Field(default_factory=list, max_length=30)

    @field_validator("*", mode="before")
    @classmethod
    def _blank(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @field_validator("source_urls", "tags", mode="before")
    @classmethod
    def _split(cls, v):
        if v is None or v == "":
            return []
        if isinstance(v, str):
            v = re.split(r"[\n,]+", v)
        return [str(s).strip() for s in v if s and str(s).strip()]

    @field_validator("source_urls")
    @classmethod
    def _urls(cls, v):
        out = []
        for u in v:
            if not URL_RE.match(u):
                raise ValueError(f"'{u}' is not a valid URL (must start with http:// or https://)")
            if u not in out:
                out.append(u)
        return out

    @field_validator("website", "linkedin_url", check_fields=False)
    @classmethod
    def _web(cls, v):
        return _fix_url(v)

    @field_validator("phone", check_fields=False)
    @classmethod
    def _phone(cls, v):
        if v and not PHONE_RE.match(v):
            raise ValueError("must be a valid phone number")
        return v

    @model_validator(mode="after")
    def _choices(self):
        for f, default in self.DEFAULTS.items():
            if getattr(self, f) is None:
                setattr(self, f, default)
        for f, key in self.CHOICES.items():
            val = getattr(self, f)
            if val is not None and val not in values(key):
                raise ValueError(f"{f}: '{val}' is not a valid option")
        return self


class PartnerIn(Base):
    CHOICES: ClassVar[dict] = {"category": "partner_categories", "relationship_status": "relationship_statuses"}
    DEFAULTS: ClassVar[dict] = {"relationship_status": "new"}
    name: str = Field(..., min_length=1, max_length=200)
    organization: Optional[str] = Field(None, max_length=200)
    category: str
    relationship_status: Optional[str] = "new"
    title: Optional[str] = Field(None, max_length=200)
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    website: Optional[str] = Field(None, max_length=500)
    linkedin_url: Optional[str] = Field(None, max_length=500)
    city: Optional[str] = Field(None, max_length=100)
    state: Optional[str] = Field(None, max_length=50)


class CompanyIn(Base):
    CHOICES: ClassVar[dict] = {"segment": "segments", "relationship_status": "company_statuses"}
    DEFAULTS: ClassVar[dict] = {"relationship_status": "new", "segment": "general"}
    name: str = Field(..., min_length=1, max_length=200)
    segment: Optional[str] = "general"
    industry: Optional[str] = Field(None, max_length=200)
    relationship_status: Optional[str] = "new"
    referral_partner_id: Optional[str] = None
    website: Optional[str] = Field(None, max_length=500)
    phone: Optional[str] = None
    email: Optional[EmailStr] = None
    address: Optional[str] = Field(None, max_length=300)
    city: Optional[str] = Field(None, max_length=100)
    state: Optional[str] = Field(None, max_length=50)
    years_in_business: Optional[float] = Field(None, ge=0, le=300)
    annual_revenue: Optional[float] = Field(None, ge=0, le=1e11)
    employee_count: Optional[int] = Field(None, ge=0, le=1_000_000)


class ContactIn(Base):
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)
    title: Optional[str] = Field(None, max_length=200)
    company_id: Optional[str] = None
    partner_id: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    linkedin_url: Optional[str] = Field(None, max_length=500)


class OpportunityIn(Base):
    CHOICES: ClassVar[dict] = {"product_type": "product_types", "stage": "deal_stages",
                               "submission_type": "submission_types"}
    DEFAULTS: ClassVar[dict] = {"stage": "lead"}
    title: Optional[str] = Field(None, max_length=200)
    company_id: str = Field(..., min_length=1)
    contact_id: Optional[str] = None
    referral_partner_id: Optional[str] = None
    requested_amount: Optional[float] = Field(None, ge=0, le=1e10)
    funding_purpose: Optional[str] = Field(None, max_length=2000)
    product_type: Optional[str] = None
    stage: Optional[str] = "lead"
    lender_name: Optional[str] = Field(None, max_length=200)
    submission_type: Optional[str] = None
    submission_date: Optional[date] = None
    expected_commission: Optional[float] = Field(None, ge=0, le=1e9)


class TaskIn(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)
    title: str = Field(..., min_length=1, max_length=300)
    due_date: Optional[date] = None
    priority: str = "normal"
    status: str = "open"
    entity_type: Optional[str] = None
    entity_id: Optional[str] = None
    notes: Optional[str] = Field(None, max_length=5000)

    @field_validator("*", mode="before")
    @classmethod
    def _blank(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @model_validator(mode="after")
    def _check(self):
        self.priority = self.priority or "normal"
        if self.priority not in values("task_priorities"):
            raise ValueError("priority: invalid option")
        if self.status not in ("open", "done"):
            raise ValueError("status must be open or done")
        if bool(self.entity_type) != bool(self.entity_id):
            raise ValueError("linked record needs both type and id")
        return self


class ActivityIn(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)
    entity_type: str
    entity_id: str = Field(..., min_length=1)
    kind: str
    summary: str = Field(..., min_length=1, max_length=5000)
    occurred_at: Optional[date] = None

    @model_validator(mode="after")
    def _check(self):
        if self.kind not in values("activity_kinds"):
            raise ValueError("kind: invalid option")
        return self


class StageIn(BaseModel):
    stage: str
    note: Optional[str] = Field(None, max_length=2000)
    confirm: bool = False
    funded_amount: Optional[float] = Field(None, ge=0, le=1e10)
    funded_date: Optional[date] = None


class CommissionIn(BaseModel):
    commission_status: str
    expected_commission: Optional[float] = Field(None, ge=0, le=1e9)
    received_commission: Optional[float] = Field(None, ge=0, le=1e9)
    received_date: Optional[date] = None
    note: Optional[str] = Field(None, max_length=2000)
    confirm: bool = False


class NoteIn(BaseModel):
    note: str = Field(..., min_length=1, max_length=2000)


class MergeIn(BaseModel):
    source_id: str = Field(..., min_length=1)


class CompleteIn(BaseModel):
    entity_type: str
    entity_id: str
    note: Optional[str] = Field(None, max_length=2000)
