from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Text, Float, ForeignKey
)
from sqlalchemy.orm import relationship, declarative_base
from datetime import datetime

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    phone = Column(String(20), nullable=False)
    role = Column(String(20), nullable=False)          # ADMIN / CLIENT / WORKER
    district = Column(String(100), default="")
    town = Column(String(100), default="")
    password = Column(String(255), nullable=False)
    status = Column(String(20), default="Pending")
    email_verified = Column(Boolean, default=False)
    otp = Column(String(10), nullable=True)
    otp_expiry = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    verified_at = Column(DateTime, nullable=True)

    # Relationships
    tasks = relationship("Task", back_populates="client", foreign_keys="Task.client_id")
    applications = relationship("Application", back_populates="worker")
    notifications = relationship("Notification", back_populates="user")
    sent_messages = relationship("Message", back_populates="sender", foreign_keys="Message.sender_id")
    received_messages = relationship("Message", back_populates="receiver", foreign_keys="Message.receiver_id")


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String(255), nullable=False)
    category = Column(String(100), nullable=False)
    budget = Column(String(50), nullable=False)
    location = Column(String(255), default="")
    description = Column(Text, default="")
    town = Column(String(100), default="")
    district = Column(String(100), default="")
    address = Column(Text, default="")
    contact_number = Column(String(20), default="")
    urgency = Column(String(50), default="Not specified")
    status = Column(String(20), default="Open")         # Open / Assigned / Completed

    client_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    client_email = Column(String(255), default="")
    client_phone = Column(String(20), default="")
    owner_name = Column(String(200), default="Client")

    assigned_worker_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    assigned_worker_name = Column(String(200), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    # Relationships
    client = relationship("User", back_populates="tasks", foreign_keys=[client_id])
    assigned_worker = relationship("User", foreign_keys=[assigned_worker_id])
    applications = relationship("Application", back_populates="task")
    messages = relationship("Message", back_populates="task")


class Application(Base):
    __tablename__ = "applications"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False)
    worker_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    worker_name = Column(String(200), default="")
    worker_email = Column(String(255), default="")
    worker_phone = Column(String(20), default="")
    client_id = Column(Integer, nullable=False)
    title = Column(String(255), default="")
    category = Column(String(100), default="")
    budget = Column(String(50), default="")
    location = Column(String(255), default="")
    status = Column(String(20), default="APPLIED")      # APPLIED / ACCEPTED / REJECTED
    applied_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    task = relationship("Task", back_populates="applications")
    worker = relationship("User", back_populates="applications")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    message = Column(Text, nullable=False)
    type = Column(String(50), default="GENERAL")
    read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationship
    user = relationship("User", back_populates="notifications")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False)
    sender_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    receiver_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    task = relationship("Task", back_populates="messages")
    sender = relationship("User", back_populates="sent_messages", foreign_keys=[sender_id])
    receiver = relationship("User", back_populates="received_messages", foreign_keys=[receiver_id])
