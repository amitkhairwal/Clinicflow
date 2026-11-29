from datetime import date, datetime
from typing import Literal, Self

from pydantic import BaseModel, EmailStr, Field, model_validator

Gender = Literal["male", "female", "other", "unknown"]
Role = Literal["admin", "clinician", "front_desk", "interface"]


class Login(BaseModel):
    email: str
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Role


class UserIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10)
    role: Role


class UserOut(BaseModel):
    id: int
    email: str
    role: Role


class PatientIn(BaseModel):
    given: str = Field(min_length=1, max_length=60)
    family: str = Field(min_length=1, max_length=60)
    birth_date: date
    gender: Gender
    phone: str | None = Field(default=None, pattern=r"^\+?[0-9 ()-]{7,20}$")

    @model_validator(mode="after")
    def not_born_in_the_future(self) -> Self:
        if self.birth_date > date.today():
            raise ValueError("birth_date cannot be in the future")
        return self


class PatientOut(BaseModel):
    id: str
    mrn: str | None
    given: str
    family: str
    birth_date: date | None
    gender: str | None
    phone: str | None = None


class AppointmentIn(BaseModel):
    patient_id: str = Field(pattern=r"^[A-Za-z0-9.\-]{1,64}$")
    start: datetime
    end: datetime
    reason: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def ends_after_start(self) -> Self:
        if self.end <= self.start:
            raise ValueError("end must be after start")
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError("times need a timezone, for example 2026-12-01T09:30:00+05:30")
        return self


class AppointmentOut(BaseModel):
    id: str
    patient_id: str | None
    start: datetime | None
    end: datetime | None
    status: str
    reason: str | None


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class NoteOut(BaseModel):
    id: int
    author_id: int
    body: str
    created_at: datetime


class AuditOut(BaseModel):
    id: int
    at: datetime
    user_id: int | None
    action: str
    resource: str
    resource_id: str | None
    outcome: str
    ip: str | None


class SmartPatient(BaseModel):
    given: str
    family: str
    birth_date: date | None
    gender: str | None


class SmartChart(BaseModel):
    server: str
    scope: str
    patient: SmartPatient
    appointments: list["AppointmentOut"]
