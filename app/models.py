from datetime import datetime, timezone
from sqlalchemy import String, Numeric, Boolean, DateTime, ForeignKey, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base
def utcnow(): return datetime.now(timezone.utc)
class Transaction(Base):
    __tablename__="transactions"
    transaction_id: Mapped[str]=mapped_column(String(100),primary_key=True)
    amount: Mapped[float]=mapped_column(Numeric(18,2),nullable=False)
    currency: Mapped[str]=mapped_column(String(3),nullable=False)
    data_conflict: Mapped[bool]=mapped_column(Boolean,default=False,nullable=False)
    providers: Mapped[dict]=mapped_column(JSON,default=dict,nullable=False)
    latest_reconciliation: Mapped[dict|None]=mapped_column(JSON,nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
class PaymentEvent(Base):
    __tablename__="payment_events"
    __table_args__=(UniqueConstraint("event_id",name="uq_payment_event_id"),)
    id: Mapped[int]=mapped_column(primary_key=True)
    event_id: Mapped[str]=mapped_column(String(150),nullable=False)
    transaction_id: Mapped[str]=mapped_column(ForeignKey("transactions.transaction_id"),nullable=False)
    provider: Mapped[str]=mapped_column(String(30),nullable=False)
    amount: Mapped[float]=mapped_column(Numeric(18,2),nullable=False)
    currency: Mapped[str]=mapped_column(String(3),nullable=False)
    status: Mapped[str]=mapped_column(String(20),nullable=False)
    reference: Mapped[str|None]=mapped_column(String(150))
    received_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
class AuditEntry(Base):
    __tablename__="audit_entries"
    id: Mapped[int]=mapped_column(primary_key=True)
    transaction_id: Mapped[str]=mapped_column(ForeignKey("transactions.transaction_id"),nullable=False)
    action: Mapped[str]=mapped_column(String(60),nullable=False)
    details: Mapped[dict]=mapped_column(JSON,nullable=False)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    approval_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    transaction_id: Mapped[str] = mapped_column(
        ForeignKey("transactions.transaction_id"), nullable=False
    )
    requested_action: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", nullable=False)
    requested_by: Mapped[str] = mapped_column(String(100), default="countersign-system", nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    review_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SimulatedExecution(Base):
    __tablename__ = "simulated_executions"
    __table_args__ = (UniqueConstraint("approval_id", name="uq_simulated_execution_approval"),)

    execution_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    approval_id: Mapped[str] = mapped_column(
        ForeignKey("approval_requests.approval_id"), nullable=False
    )
    transaction_id: Mapped[str] = mapped_column(
        ForeignKey("transactions.transaction_id"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    result: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
