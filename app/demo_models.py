"""Owner-scoped membership for explicitly imported demo documents."""
from uuid import UUID
from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class DemoDocument(Base):
    __tablename__ = 'demo_documents'
    __table_args__ = (UniqueConstraint('owner_id', 'demo_key', name='uq_demo_owner_key'),)
    document_id: Mapped[UUID] = mapped_column(ForeignKey('documents.id', ondelete='CASCADE'), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    demo_key: Mapped[str] = mapped_column(String(100), nullable=False)
