"""Export all SQLAlchemy models for Alembic migrations and runtime queries."""

from app.core.database import Base
from app.models.biometrics import (
    ConsentRecord,
    DataDeletionRequest,
    FaceEmbedding,
    FaceRecord,
    SearchResult,
    SearchSession,
)
from app.models.events import (
    Album,
    Event,
    EventCollaborator,
    EventMembership,
    EventPermission,
)
from app.models.photos import Download, Favorite, Photo
from app.models.saas import (
    ActivityLog,
    Notification,
    Payment,
    Subscription,
    SubscriptionPlan,
    SupportRequest,
)
from app.models.users import OTPVerification, PhotographerProfile, User, UserSession

__all__ = [
    "Base",
    "User",
    "PhotographerProfile",
    "OTPVerification",
    "UserSession",
    "Event",
    "EventCollaborator",
    "EventPermission",
    "Album",
    "EventMembership",
    "Photo",
    "Favorite",
    "Download",
    "FaceRecord",
    "FaceEmbedding",
    "ConsentRecord",
    "SearchSession",
    "SearchResult",
    "DataDeletionRequest",
    "SubscriptionPlan",
    "Subscription",
    "Payment",
    "Notification",
    "ActivityLog",
    "SupportRequest",
]
