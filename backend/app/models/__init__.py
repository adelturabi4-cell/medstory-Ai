from datetime import UTC, datetime
from sqlalchemy import Column, String, Integer, DateTime, Text, JSON, Boolean, ForeignKey
from ..database import Base

def now():
    return datetime.now(UTC).replace(tzinfo=None)

class User(Base):
    __tablename__ = 'users'
    id = Column(String, primary_key=True)
    username = Column(String, unique=True, nullable=False)
    password = Column(String, nullable=False)

class Login(Base):
    __tablename__ = 'platform_sessions'
    digest = Column(String, primary_key=True)
    owner = Column(String, ForeignKey('users.id'), nullable=False)
    expires = Column(DateTime, nullable=False)

class Report(Base):
    __tablename__ = 'reports'
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    stored_name = Column(String, nullable=False)
    mime_type = Column(String, nullable=False)
    size = Column(Integer, nullable=False)
    uploaded_at = Column(DateTime, default=now)
    review_status = Column(String, default='uploaded')
    story_status = Column(String, default='not_started')

class ReportContext(Base):
    __tablename__ = 'report_context'
    report_id = Column(String, primary_key=True)
    symptoms = Column(Text, nullable=True)
    language = Column(String, nullable=False, default='English')

class ReportPain(Base):
    __tablename__ = 'report_pain'
    report_id = Column(String, primary_key=True)
    regions = Column(JSON, nullable=False)

class ReviewFact(Base):
    __tablename__ = 'review_facts'
    report_id = Column(String, primary_key=True)
    fact_id = Column(String, primary_key=True)
    status = Column(String, default='pending', nullable=False)
    value = Column(String, nullable=True)

class ReviewAudit(Base):
    __tablename__ = 'review_audits'
    report_id = Column(String, ForeignKey('review_links.report_id'), primary_key=True)
    entries = Column(JSON, nullable=False, default=list)

class ReviewLink(Base):
    """Legacy unowned records remain inaccessible until explicitly assigned."""
    __tablename__ = 'review_links'
    report_id = Column(String, ForeignKey('reports.id'), primary_key=True)
    owner = Column(String, ForeignKey('users.id'), nullable=False, index=True)
    source_id = Column(String, unique=True, nullable=False)
    sha256 = Column(String, nullable=False)
    review_id = Column(String, unique=True, nullable=False)
    revision = Column(Integer, nullable=False)
    source_language = Column(String, nullable=False)
    original = Column(JSON, nullable=False)
    projection = Column(JSON, nullable=False)
    summary = Column(JSON, nullable=True)
    note = Column(Boolean, nullable=False, default=False)

class Job(Base):
    __tablename__ = 'platform_jobs'
    id = Column(String, primary_key=True)
    report_id = Column(String, ForeignKey('review_links.report_id'), index=True, nullable=False)
    owner = Column(String, ForeignKey('users.id'), nullable=False)
    revision = Column(Integer, nullable=False)
    review_id = Column(String, nullable=False)
    engine_id = Column(String, unique=True, nullable=False)
    languages = Column(JSON, nullable=False)
    state = Column(String, nullable=False)
    created = Column(DateTime, default=now)
    manifest = Column(JSON, nullable=True)

class Pipeline(Base):
    __tablename__ = 'report_pipelines'
    report_id = Column(String, ForeignKey('review_links.report_id'), primary_key=True)
    owner = Column(String, ForeignKey('users.id'), nullable=False, index=True)
    state = Column(String, nullable=False, default='running')
    phase = Column(String, nullable=False, default='understanding')
    message = Column(String, nullable=True)
    job_id = Column(String, nullable=True)
    audit = Column(JSON, nullable=False, default=dict)
    updated = Column(DateTime, default=now, onupdate=now)
