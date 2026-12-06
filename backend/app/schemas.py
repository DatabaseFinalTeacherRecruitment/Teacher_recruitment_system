"""前端送進來的資料格式（Pydantic 模型）。欄位長度與值域對應 database/schema.sql。"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

SubjectId = str  # 兩碼大寫英文字母，例如 CH、MA
_SUBJECT = Field(pattern=r"^[A-Z]{2}$", examples=["CH"])
_SESSION = Field(pattern=r"^[0-9]{3}(0[1-9]|[1-9][0-9])$", examples=["11504"])

# 身分證字號字母對照（含新式居留證）
_ID_LETTER = dict(zip("ABCDEFGHJKLMNPQRSTUVXYWZIO", range(10, 36)))


def is_valid_tw_id(value: str) -> bool:
    if len(value) != 10 or value[0] not in _ID_LETTER or not value[1:].isdigit():
        return False
    if value[1] not in "1289":
        return False
    n = _ID_LETTER[value[0]]
    total = n // 10 + (n % 10) * 9
    total += sum(int(d) * w for d, w in zip(value[1:9], range(8, 0, -1)))
    total += int(value[9])
    return total % 10 == 0


# ---------- 帳號 ----------
class LoginIn(BaseModel):
    username: str = Field(max_length=50, description="考生填身分證字號；管理者填管理者帳號")
    password: str = Field(min_length=1, max_length=72)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Literal["candidate", "admin"]
    username: str


class ChangePasswordIn(BaseModel):
    old_password: str = Field(max_length=72)
    new_password: str = Field(min_length=8, max_length=72)


# ---------- 個人資料 ----------
class ProfileIn(BaseModel):
    email: str = Field(max_length=100, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    last_name: str = Field(min_length=1, max_length=20)
    first_name: str = Field(min_length=1, max_length=30)
    gender: Literal["男", "女"]
    phone_number: str = Field(min_length=1, max_length=20)
    birth_date: date
    contact_address: str = Field(min_length=1, max_length=255)
    permanent_address: str = Field(min_length=1, max_length=255)
    military_status: Literal["免役", "未役", "服役中", "役畢"]
    internship_school: Optional[str] = Field(default=None, max_length=100)
    photo_url: str = Field(min_length=1, max_length=255)


class RegisterIn(BaseModel):
    candidate_id: str = Field(description="身分證字號，作為登入帳號", examples=["A123456789"])
    password: str = Field(min_length=8, max_length=72)
    profile: ProfileIn

    @field_validator("candidate_id")
    @classmethod
    def _check_id(cls, v: str) -> str:
        v = v.strip().upper()
        if not is_valid_tw_id(v):
            raise ValueError("身分證字號格式或檢查碼錯誤")
        return v


# ---------- 學經歷（四類）----------
class EducationIn(BaseModel):
    degree_level: Literal["高中", "副學士", "學士", "碩士", "博士"]
    school_name: str = Field(min_length=1, max_length=100)
    major_department: str = Field(min_length=1, max_length=100)
    edu_status: Literal["畢業", "肄業", "在學"] = "畢業"
    graduation_year_month: Optional[str] = Field(
        default=None, pattern=r"^[0-9]{4}(0[1-9]|1[0-2])$", description="YYYYMM"
    )

    @model_validator(mode="after")
    def _grad(self):
        if self.edu_status == "畢業" and not self.graduation_year_month:
            raise ValueError("畢業者必須填寫畢業年月")
        return self


class CteIn(BaseModel):
    cert_number: str = Field(min_length=1, max_length=50)
    program_school: str = Field(min_length=1, max_length=100)
    te_credits: Decimal = Field(ge=0, max_digits=4, decimal_places=1)
    has_special_edu_credits: bool = False
    subject_id: SubjectId = _SUBJECT
    subject_credits: Decimal = Field(ge=0, max_digits=4, decimal_places=1)


class CertificateIn(BaseModel):
    certificate_number: str = Field(min_length=1, max_length=50)
    subject_id: SubjectId = _SUBJECT
    issue_date: date


class ExperienceIn(BaseModel):
    school_name: str = Field(min_length=1, max_length=100)
    job_title: str = Field(min_length=1, max_length=50)
    start_date: date
    end_date: Optional[date] = None

    @model_validator(mode="after")
    def _dates(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("服務終止日不可早於起始日")
        return self


# ---------- 報名 ----------
class CoiIn(BaseModel):
    stakeholder_name: str = Field(min_length=1, max_length=50, description="本校教職員工姓名")
    relationship: str = Field(min_length=1, max_length=50)


class ApplicationIn(BaseModel):
    session_id: str = _SESSION
    subject_id: SubjectId = _SUBJECT
    coi_declarations: list[CoiIn] = Field(default_factory=list, description="利益衝突迴避申報，可為空")
    confirm: bool = Field(description="考生確認送出後不得修改或取消，必須為 true")

    @field_validator("confirm")
    @classmethod
    def _confirm(cls, v: bool) -> bool:
        if not v:
            raise ValueError("必須確認送出後不得修改或取消報名")
        return v

    @model_validator(mode="after")
    def _unique_names(self):
        names = [c.stakeholder_name for c in self.coi_declarations]
        if len(names) != len(set(names)):
            raise ValueError("同一報名不可重複申報同名關係者")
        return self


# ---------- 管理端：場次 ----------
class SessionBase(BaseModel):
    session_name: str = Field(min_length=1, max_length=100)
    inquiry_start_at: datetime
    inquiry_end_at: datetime
    registration_start_at: datetime
    registration_end_at: datetime
    prelim_exam_date: date
    secondary_exam_date: date
    require_teaching_cert: bool = False
    require_cte: bool = False
    require_bachelor: bool = True
    fee: int = Field(default=0, ge=0)


ExamType = Literal["正式教師", "兼任教師", "代理代課第一招", "代理代課第二招", "代理代課第三招以上"]
_EXAM_TYPE = Field(default=None, description="甄選類型（選填）：有填時依計畫書規則自動設定三個資格勾選，"
                                             "並把類型補進場次名稱；類型本身不另存欄位")


class SessionCreate(SessionBase):
    exam_type: Optional[ExamType] = _EXAM_TYPE
    session_id: str = _SESSION


class SessionUpdate(BaseModel):
    """只需傳要修改的欄位。"""
    exam_type: Optional[ExamType] = _EXAM_TYPE
    session_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    inquiry_start_at: Optional[datetime] = None
    inquiry_end_at: Optional[datetime] = None
    registration_start_at: Optional[datetime] = None
    registration_end_at: Optional[datetime] = None
    prelim_exam_date: Optional[date] = None
    secondary_exam_date: Optional[date] = None
    require_teaching_cert: Optional[bool] = None
    require_cte: Optional[bool] = None
    require_bachelor: Optional[bool] = None
    fee: Optional[int] = Field(default=None, ge=0)


class QuotaIn(BaseModel):
    quota: int = Field(gt=0)
    prelim_threshold: Optional[Decimal] = Field(default=None, ge=0, le=100, decimal_places=2)
    secondary_threshold: Optional[Decimal] = Field(default=None, ge=0, le=100, decimal_places=2)


class PublishIn(BaseModel):
    stage: Literal["ticket", "prelim", "secondary"] = Field(description="准考證 / 初試 / 複試")
    open: bool = True
    open_at: Optional[datetime] = Field(default=None, description="開放查詢時間；不填表示立即")


class PaymentIn(BaseModel):
    """出納組回傳的已繳費名單，可給報名序號或身分證字號。"""
    application_ids: list[int] = Field(default_factory=list)
    candidate_ids: list[str] = Field(default_factory=list)
    is_paid: bool = True


class ScoreItem(BaseModel):
    ticket_number: Optional[str] = Field(default=None, max_length=20)
    application_id: Optional[int] = None
    score: Optional[Decimal] = Field(ge=0, le=100, decimal_places=2, description="null 表示缺考／清除")

    @model_validator(mode="after")
    def _key(self):
        if (self.ticket_number is None) == (self.application_id is None):
            raise ValueError("ticket_number 與 application_id 須擇一提供")
        return self


class ScoresIn(BaseModel):
    items: list[ScoreItem] = Field(min_length=1)


class _AppKey(BaseModel):
    ticket_number: Optional[str] = Field(default=None, max_length=20)
    application_id: Optional[int] = None

    @model_validator(mode="after")
    def _key(self):
        if (self.ticket_number is None) == (self.application_id is None):
            raise ValueError("ticket_number 與 application_id 須擇一提供")
        return self


class PrelimResultItem(_AppKey):
    result: Optional[Literal["通過", "未通過"]] = Field(description="null 表示清除")
    is_secondary_qualified: Optional[bool] = Field(
        default=None, description="複試資格；不填時「通過」=有資格、其他=無資格")


class SecondaryResultItem(_AppKey):
    result: Optional[Literal["正取", "備取", "未錄取"]] = Field(description="null 表示清除")
    rank: Optional[int] = Field(default=None, gt=0, le=32767,
                                description="正取／備取的名次（同場次同科同結果內不重複）；不填則排在該組最後")


class PrelimResultsIn(BaseModel):
    items: list[PrelimResultItem] = Field(min_length=1)


class SecondaryResultsIn(BaseModel):
    items: list[SecondaryResultItem] = Field(min_length=1)


class TicketIn(BaseModel):
    """試務人員核定要配發准考證的報名；不傳則配發給全部已繳費、尚未配發者。"""
    application_ids: Optional[list[int]] = Field(default=None, min_length=1)


class ResumeTarget(BaseModel):
    candidate_id: str = Field(max_length=10)
    session_id: Optional[str] = Field(default=None, description="不填 = 最新履歷；填場次 = 該場次報名當下的履歷")


class ResumeExportIn(BaseModel):
    targets: list[ResumeTarget] = Field(min_length=1, max_length=500)


class ApplicationAdminUpdate(BaseModel):
    """試務人員人工核定。只需傳要修改的欄位。"""
    prelim_score: Optional[Decimal] = Field(default=None, ge=0, le=100, decimal_places=2)
    prelim_result: Optional[Literal["通過", "未通過"]] = None
    is_secondary_qualified: Optional[bool] = None
    secondary_score: Optional[Decimal] = Field(default=None, ge=0, le=100, decimal_places=2)
    secondary_result: Optional[Literal["正取", "備取", "未錄取"]] = None
    remarks: Optional[str] = Field(default=None, max_length=255)
