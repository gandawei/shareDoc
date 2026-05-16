from datetime import datetime, timezone, date
from sqlalchemy import BigInteger, Boolean, Column, Integer, String, DateTime, Date, ForeignKey, UniqueConstraint
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(128), nullable=False)
    is_admin = Column(Boolean, default=False, nullable=False)

    # 功能开关（管理员配置）
    enable_rename = Column(Boolean, default=True, nullable=False)
    enable_rotate = Column(Boolean, default=True, nullable=False)
    file_size_limit_mb = Column(Integer, default=10, nullable=False)

    # API 每日限额（0 = 不限制）
    baidu_ocr_daily_limit = Column(Integer, default=100, nullable=False)
    deepseek_daily_limit = Column(Integer, default=50, nullable=False)
    upload_daily_limit = Column(Integer, default=0, nullable=False)

    # 账号到期日期（null = 永不过期）
    expire_date = Column(Date, nullable=True)

    # 登录保护
    failed_login_count = Column(Integer, default=0, nullable=False)
    login_locked_until = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    files = relationship("UploadedFile", back_populates="uploader")
    api_usage = relationship("ApiUsage", back_populates="user", cascade="all, delete-orphan")


class UploadedFile(Base):
    __tablename__ = "files"

    id = Column(Integer, primary_key=True, autoincrement=True)
    filename = Column(String(256), nullable=False)
    original_name = Column(String(256), nullable=False)
    file_size = Column(BigInteger, nullable=False)
    file_path = Column(String(512), nullable=False)
    uploaded_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    download_count = Column(Integer, default=0, nullable=False)
    uploader_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    uploader = relationship("User", back_populates="files")


class ApiUsage(Base):
    __tablename__ = "api_usage"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    date = Column(Date, default=lambda: date.today(), nullable=False)
    api_type = Column(String(32), nullable=False)  # "baidu_ocr" or "deepseek"
    count = Column(Integer, default=0, nullable=False)

    user = relationship("User", back_populates="api_usage")

    __table_args__ = (
        UniqueConstraint("user_id", "date", "api_type", name="uq_user_date_api"),
    )


class SystemConfig(Base):
    __tablename__ = "system_config"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(64), unique=True, nullable=False, index=True)
    value = Column(String(1024), nullable=False, default="")


