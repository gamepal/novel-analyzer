import enum


class TaskStatus(str, enum.Enum):
    UPLOADED = "UPLOADED"
    PROCESSING_B = "PROCESSING_B"
    PROCESSING_C = "PROCESSING_C"
    PROCESSING_D = "PROCESSING_D"
    PROCESSING_E = "PROCESSING_E"
    PROCESSING_F = "PROCESSING_F"
    DONE = "DONE"
    DONE_DEGRADED = "DONE_DEGRADED"
    FAILED = "FAILED"
    OVERLIMIT = "OVERLIMIT"
    QUALITY_ERROR = "QUALITY_ERROR"


class Tier(str, enum.Enum):
    SHORT = "short"
    STANDARD = "standard"


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    USER = "user"


class NodeCardQuality(str, enum.Enum):
    NORMAL = "normal"
    DEGRADED = "degraded"


class ChapterVersionStatus(str, enum.Enum):
    PENDING = "pending"
    DONE = "done"
    FLAGGED = "flagged"


class ChapterVersionCreatedBy(str, enum.Enum):
    AUTO = "auto"
    MANUAL = "manual"


class AuditActionType(str, enum.Enum):
    REGENERATE = "regenerate"
    ADOPT = "adopt"
    ROLLBACK = "rollback"
    MANUAL_RESTART = "manual_restart"


class TokenLogStage(str, enum.Enum):
    B = "B"
    C = "C"
    D = "D"
    E = "E"
