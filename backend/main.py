import os
import secrets
import random
import smtplib
from email.mime.text import MIMEText
from datetime import datetime, timedelta
from typing import Optional, List

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from openai import OpenAI
from pydantic import BaseModel, EmailStr
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db, create_tables
from app.models import User, Task, Application, Notification, Message

load_dotenv()

app = FastAPI(title="IWS.LK Backend")

# ---------------- Startup ----------------
@app.on_event("startup")
def on_startup():
    create_tables()

# ---------------- Environment ----------------
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
SECRET_KEY = os.getenv("SECRET_KEY", "change_this_secret_key")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
MAIL_USERNAME = os.getenv("MAIL_USERNAME")
MAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
MAIL_FROM = os.getenv("MAIL_FROM", MAIL_USERNAME)
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")

# ---------------- CORS ----------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

openai_client = OpenAI(api_key=GROQ_API_KEY, base_url="https://api.groq.com/openai/v1") if GROQ_API_KEY else None
magic_tokens = {}


def now_dt():
    return datetime.utcnow()

def generate_otp():
    return str(random.randint(100000, 999999))

def send_email(to_email, subject, body):
    if not MAIL_USERNAME or not MAIL_PASSWORD:
        raise HTTPException(status_code=500, detail="Mail configuration missing")
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = MAIL_FROM
    msg["To"] = to_email
    try:
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(MAIL_USERNAME, MAIL_PASSWORD)
        server.sendmail(MAIL_FROM, to_email, msg.as_string())
        server.quit()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Email sending failed: {str(e)}")

def serialize_user(user):
    return {
        "id": str(user.id),
        "first_name": user.first_name or "",
        "last_name": user.last_name or "",
        "name": f"{user.first_name or ''} {user.last_name or ''}".strip(),
        "email": user.email or "",
        "role": user.role or "",
        "phone": user.phone or "",
        "district": user.district or "",
        "town": user.town or "",
        "status": user.status or "Pending",
        "email_verified": user.email_verified or False,
        "created_at": user.created_at.isoformat() if user.created_at else "",
    }

def serialize_task(task, include_private=False):
    data = {
        "id": str(task.id),
        "title": task.title or "",
        "category": task.category or "",
        "budget": task.budget or "",
        "location": task.location or "",
        "description": task.description or "",
        "status": task.status or "Open",
        "town": task.town or "",
        "district": task.district or "",
        "address": task.address or "",
        "urgency": task.urgency or "Not specified",
        "ownerName": task.owner_name or "Client",
        "assignedWorkerId": str(task.assigned_worker_id) if task.assigned_worker_id else None,
        "assignedWorkerName": task.assigned_worker_name,
        "createdAt": task.created_at.isoformat() if task.created_at else "",
        "completedAt": task.completed_at.isoformat() if task.completed_at else "",
    }
    if include_private:
        data.update({
            "clientId": str(task.client_id),
            "clientEmail": task.client_email or "",
            "clientPhone": task.client_phone or "",
            "contact_number": task.contact_number or "",
        })
    return data

def serialize_application(app_item):
    return {
        "id": str(app_item.id),
        "taskId": str(app_item.task_id),
        "workerId": str(app_item.worker_id),
        "workerName": app_item.worker_name or "",
        "workerEmail": app_item.worker_email or "",
        "workerPhone": app_item.worker_phone or "",
        "clientId": str(app_item.client_id),
        "title": app_item.title or "",
        "category": app_item.category or "",
        "budget": app_item.budget or "",
        "location": app_item.location or "",
        "status": app_item.status or "APPLIED",
        "appliedAt": app_item.applied_at.isoformat() if app_item.applied_at else "",
    }

def create_token(user):
    payload = {
        "sub": user.email,
        "role": user.role,
        "exp": datetime.utcnow() + timedelta(hours=24),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def get_current_user(authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    if not authorization:
        raise HTTPException(status_code=401, detail="Authorization header missing")
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid authorization format")
    token = authorization.split(" ")[1]
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email = payload.get("sub")
        if not email:
            raise HTTPException(status_code=401, detail="Invalid token")
        user = db.query(User).filter(User.email == email.lower()).first()
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

def require_roles(allowed_roles):
    allowed_upper = [r.upper() for r in allowed_roles]
    def checker(current_user: User = Depends(get_current_user)):
        if str(current_user.role).upper() not in allowed_upper:
            raise HTTPException(status_code=403, detail="Access denied")
        return current_user
    return checker

def create_notification(user_id, message, type_="GENERAL", db=None):
    if not user_id or not db:
        return
    notif = Notification(user_id=user_id, message=message, type=type_, read=False, created_at=now_dt())
    db.add(notif)
    db.commit()

def notify_admins(message, type_="ADMIN", db=None):
    if not db:
        return
    admins = db.query(User).filter(User.role == "ADMIN").all()
    for admin in admins:
        db.add(Notification(user_id=admin.id, message=message, type=type_, read=False, created_at=now_dt()))
    db.commit()

def get_chat_fallback_reply(message, user_role):
    text = message.lower()
    if "post task" in text or "create task" in text:
        return "To post a task, go to Client Dashboard > Post Task, fill the details, and submit."
    if "apply" in text or "job" in text:
        return "To apply for a job, open Available Tasks and click Apply."
    if "dashboard" in text:
        return f"Your {user_role.lower()} dashboard shows your stats, tasks, jobs, and activity."
    if "profile" in text:
        return "You can update your profile from the Profile page."
    return "AI is temporarily unavailable. I can still help with posting tasks, applying jobs, dashboard, profile, and notifications."


# --- Pydantic Models ---
class RegisterRequest(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    phone: str
    role: str
    district: str
    town: str
    password: str

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class VerifyOtpRequest(BaseModel):
    email: EmailStr
    otp: str

class ResendOtpRequest(BaseModel):
    email: EmailStr

class TaskRequest(BaseModel):
    title: str
    category: str
    budget: str
    location: str
    description: Optional[str] = ""
    town: Optional[str] = ""
    district: Optional[str] = ""
    address: Optional[str] = ""
    contact_number: Optional[str] = ""
    urgency: Optional[str] = "Not specified"

class UpdateProfileRequest(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    district: Optional[str] = None
    town: Optional[str] = None

class ChatRequest(BaseModel):
    message: str

class MagicLinkEmailRequest(BaseModel):
    email: EmailStr

class MagicLinkVerifyRequest(BaseModel):
    token: str

class MessageRequest(BaseModel):
    task_id: str
    receiver_id: str
    text: str


# --- Root ---
@app.get("/")
def home():
    return {"message": "IWS.LK backend running successfully (PostgreSQL)"}


# --- Auth ---
@app.post("/auth/register")
def register_user(data: RegisterRequest, db: Session = Depends(get_db)):
    email = data.email.lower().strip()
    role = data.role.upper().strip()
    if role == "ADMIN":
        raise HTTPException(status_code=403, detail="Admin registration is not allowed")
    if role not in ["CLIENT", "WORKER"]:
        raise HTTPException(status_code=400, detail="Invalid role")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="User already exists")

    hashed = bcrypt.hashpw(data.password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    otp = generate_otp()
    new_user = User(
        first_name=data.first_name.strip(), last_name=data.last_name.strip(),
        email=email, phone=data.phone.strip(), role=role,
        district=data.district.strip(), town=data.town.strip(),
        password=hashed, status="Pending", email_verified=False,
        otp=otp, otp_expiry=now_dt() + timedelta(minutes=10), created_at=now_dt(),
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    send_email(email, "IWS.LK Email Verification OTP",
        f"Hello {new_user.first_name},\n\nYour OTP is: {otp}\n\nExpires in 10 minutes.\n\nIWS.LK Team")
    notify_admins(f"New {role} registered: {new_user.first_name} {new_user.last_name}", "USER", db=db)
    return {"message": "Account created. OTP sent to email.", "user_id": str(new_user.id), "email": email, "requires_verification": True}

@app.post("/auth/verify-otp")
def verify_otp(data: VerifyOtpRequest, db: Session = Depends(get_db)):
    email = data.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.email_verified:
        return {"message": "Email already verified"}
    if not user.otp or not user.otp_expiry:
        raise HTTPException(status_code=400, detail="OTP not found. Please resend OTP.")
    if now_dt() > user.otp_expiry:
        raise HTTPException(status_code=400, detail="OTP expired. Please resend OTP.")
    if user.otp != data.otp.strip():
        raise HTTPException(status_code=400, detail="Invalid OTP")
    user.email_verified = True
    user.status = "Active"
    user.verified_at = now_dt()
    user.otp = None
    user.otp_expiry = None
    db.commit()
    return {"message": "Email verified successfully. You can now login."}

@app.post("/auth/resend-otp")
def resend_otp(data: ResendOtpRequest, db: Session = Depends(get_db)):
    email = data.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.email_verified:
        return {"message": "Email already verified"}
    otp = generate_otp()
    user.otp = otp
    user.otp_expiry = now_dt() + timedelta(minutes=10)
    db.commit()
    send_email(email, "IWS.LK New Verification OTP", f"Your new OTP is: {otp}\n\nExpires in 10 minutes.")
    return {"message": "New OTP sent successfully"}

@app.post("/auth/login")
def login_user(data: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email.lower().strip()).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    stored = user.password
    if isinstance(stored, str):
        stored = stored.encode("utf-8")
    if not bcrypt.checkpw(data.password.encode("utf-8"), stored):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.email_verified:
        raise HTTPException(status_code=403, detail="Please verify your email before login")
    token = create_token(user)
    return {"message": "Login successful", "token": token, "access_token": token, "user": serialize_user(user)}

@app.get("/auth/me")
def get_me(current_user: User = Depends(get_current_user)):
    return serialize_user(current_user)

@app.post("/auth/send-magic-link")
def send_magic_link(data: MagicLinkEmailRequest, db: Session = Depends(get_db)):
    email = data.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.email_verified:
        raise HTTPException(status_code=403, detail="Please verify your email first")
    token = secrets.token_urlsafe(32)
    magic_tokens[token] = {"email": email, "expires": now_dt() + timedelta(minutes=10)}
    magic_link = f"{FRONTEND_URL}/magic-login?token={token}"
    send_email(email, "IWS.LK Magic Login Link", f"Click to login:\n{magic_link}\n\nExpires in 10 minutes.")
    return {"message": "Magic link sent successfully. Check your email."}

@app.post("/auth/verify-magic-link")
def verify_magic_link(data: MagicLinkVerifyRequest, db: Session = Depends(get_db)):
    token = data.token.strip()
    if token not in magic_tokens:
        raise HTTPException(status_code=400, detail="Invalid token")
    record = magic_tokens[token]
    if record["expires"] < now_dt():
        del magic_tokens[token]
        raise HTTPException(status_code=400, detail="Token expired")
    user = db.query(User).filter(User.email == record["email"]).first()
    if not user:
        del magic_tokens[token]
        raise HTTPException(status_code=404, detail="User not found")
    jwt_token = create_token(user)
    del magic_tokens[token]
    return {"message": "Magic link login successful", "token": jwt_token, "access_token": jwt_token, "user": serialize_user(user)}


# --- Profile ---
@app.put("/user/profile")
def update_profile(data: UpdateProfileRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    updated = False
    if data.first_name is not None: current_user.first_name = data.first_name.strip(); updated = True
    if data.last_name is not None: current_user.last_name = data.last_name.strip(); updated = True
    if data.phone is not None: current_user.phone = data.phone.strip(); updated = True
    if data.district is not None: current_user.district = data.district.strip(); updated = True
    if data.town is not None: current_user.town = data.town.strip(); updated = True
    if not updated:
        raise HTTPException(status_code=400, detail="No profile data provided")
    db.commit()
    db.refresh(current_user)
    return {"message": "Profile updated successfully", "user": serialize_user(current_user)}


# --- Client ---
@app.get("/client/dashboard")
def client_dashboard(current_user: User = Depends(require_roles(["CLIENT", "ADMIN"])), db: Session = Depends(get_db)):
    is_admin = current_user.role == "ADMIN"
    q = db.query(Task) if is_admin else db.query(Task).filter(Task.client_id == current_user.id)
    tasks = q.all()
    pq = db.query(Application).filter(Application.status == "APPLIED")
    if not is_admin:
        pq = pq.filter(Application.client_id == current_user.id)
    return {"stats": {
        "tasksPosted": len(tasks),
        "openTasks": sum(1 for t in tasks if t.status == "Open"),
        "assignedTasks": sum(1 for t in tasks if t.status == "Assigned"),
        "completedTasks": sum(1 for t in tasks if t.status == "Completed"),
        "pendingApplications": pq.count(),
    }}

@app.get("/client/tasks")
def get_client_tasks(current_user: User = Depends(require_roles(["CLIENT", "ADMIN"])), db: Session = Depends(get_db)):
    q = db.query(Task) if current_user.role == "ADMIN" else db.query(Task).filter(Task.client_id == current_user.id)
    return [serialize_task(t, include_private=True) for t in q.order_by(Task.created_at.desc()).all()]

@app.get("/tasks/my-tasks")
def get_my_tasks(current_user: User = Depends(require_roles(["CLIENT", "ADMIN"])), db: Session = Depends(get_db)):
    return get_client_tasks(current_user, db)

def create_task_common(data, current_user, db):
    title = data.title.strip()
    category = data.category.strip()
    budget = str(data.budget).strip()
    description = (data.description or "").strip()
    if not title: raise HTTPException(status_code=400, detail="Title is required")
    if not category: raise HTTPException(status_code=400, detail="Category is required")
    if not budget: raise HTTPException(status_code=400, detail="Budget is required")
    if not description: raise HTTPException(status_code=400, detail="Description is required")
    owner_name = f"{current_user.first_name or ''} {current_user.last_name or ''}".strip()
    new_task = Task(
        title=title, category=category, budget=budget, location=(data.location or "").strip(),
        description=description,
        town=(data.town.strip() if data.town else current_user.town or ""),
        district=(data.district.strip() if data.district else current_user.district or ""),
        address=(data.address or "").strip(),
        contact_number=(data.contact_number.strip() if data.contact_number else current_user.phone or ""),
        urgency=(data.urgency or "Not specified").strip(),
        status="Open", client_id=current_user.id,
        client_email=current_user.email or "", client_phone=current_user.phone or "",
        owner_name=owner_name or "Client", created_at=now_dt(),
    )
    db.add(new_task)
    db.commit()
    db.refresh(new_task)
    notify_admins(f"New task posted: {new_task.title}", "TASK", db=db)
    return {"message": "Task created successfully", "id": str(new_task.id), "task": serialize_task(new_task, include_private=True)}

@app.post("/client/tasks")
def create_task_client_route(data: TaskRequest, current_user: User = Depends(require_roles(["CLIENT", "ADMIN"])), db: Session = Depends(get_db)):
    return create_task_common(data, current_user, db)

@app.post("/tasks/")
def create_task_general_route(data: TaskRequest, current_user: User = Depends(require_roles(["CLIENT", "ADMIN"])), db: Session = Depends(get_db)):
    return create_task_common(data, current_user, db)

@app.get("/client/tasks/{task_id}/applications")
def get_applications_for_task(task_id: int, current_user: User = Depends(require_roles(["CLIENT", "ADMIN"])), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task: raise HTTPException(status_code=404, detail="Task not found")
    if current_user.role != "ADMIN" and task.client_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    apps = db.query(Application).filter(Application.task_id == task_id).order_by(Application.applied_at.desc()).all()
    return [serialize_application(a) for a in apps]

@app.put("/client/applications/{application_id}/accept")
def accept_application(application_id: int, current_user: User = Depends(require_roles(["CLIENT", "ADMIN"])), db: Session = Depends(get_db)):
    app_item = db.query(Application).filter(Application.id == application_id).first()
    if not app_item: raise HTTPException(status_code=404, detail="Application not found")
    if current_user.role != "ADMIN" and app_item.client_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    task = db.query(Task).filter(Task.id == app_item.task_id).first()
    if not task: raise HTTPException(status_code=404, detail="Task not found")
    app_item.status = "ACCEPTED"
    db.query(Application).filter(Application.task_id == app_item.task_id, Application.id != app_item.id).update({"status": "REJECTED"})
    task.status = "Assigned"
    task.assigned_worker_id = app_item.worker_id
    task.assigned_worker_name = app_item.worker_name
    db.commit()
    create_notification(app_item.worker_id, f"Your application for '{app_item.title}' was accepted.", "APPLICATION", db=db)
    return {"message": "Application accepted successfully"}

@app.put("/client/applications/{application_id}/reject")
def reject_application(application_id: int, current_user: User = Depends(require_roles(["CLIENT", "ADMIN"])), db: Session = Depends(get_db)):
    app_item = db.query(Application).filter(Application.id == application_id).first()
    if not app_item: raise HTTPException(status_code=404, detail="Application not found")
    if current_user.role != "ADMIN" and app_item.client_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    app_item.status = "REJECTED"
    db.commit()
    create_notification(app_item.worker_id, f"Your application for '{app_item.title}' was rejected.", "APPLICATION", db=db)
    return {"message": "Application rejected successfully"}

@app.get("/client/top-workers")
def get_top_workers(current_user: User = Depends(require_roles(["CLIENT", "ADMIN"])), db: Session = Depends(get_db)):
    workers = db.query(User).filter(User.role == "WORKER").limit(5).all()
    return [{"id": str(w.id), "name": f"{w.first_name or ''} {w.last_name or ''}".strip(), "district": w.district or "", "town": w.town or "", "skill": "General Service", "rating": 4.5} for w in workers]


# --- Worker ---
@app.get("/worker/dashboard")
def worker_dashboard(current_user: User = Depends(require_roles(["WORKER", "ADMIN"])), db: Session = Depends(get_db)):
    wid = current_user.id
    return {"stats": {
        "availableJobs": db.query(Task).filter(Task.status == "Open").count(),
        "appliedJobs": db.query(Application).filter(Application.worker_id == wid).count(),
        "assignedJobs": db.query(Task).filter(Task.assigned_worker_id == wid, Task.status == "Assigned").count(),
        "completedJobs": db.query(Task).filter(Task.assigned_worker_id == wid, Task.status == "Completed").count(),
        "averageRating": 4.8,
    }}

@app.get("/worker/tasks")
def get_worker_tasks(current_user: User = Depends(require_roles(["WORKER", "ADMIN"])), db: Session = Depends(get_db)):
    tasks = db.query(Task).filter(Task.status == "Open").order_by(Task.created_at.desc()).all()
    return [serialize_task(t) for t in tasks]

@app.get("/tasks/")
def get_public_tasks(authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    tasks = db.query(Task).filter(Task.status == "Open").order_by(Task.created_at.desc()).all()
    return [serialize_task(t) for t in tasks]

@app.post("/worker/tasks/{task_id}/apply")
def apply_for_task(task_id: int, current_user: User = Depends(require_roles(["WORKER", "ADMIN"])), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task: raise HTTPException(status_code=404, detail="Task not found")
    if task.status != "Open": raise HTTPException(status_code=400, detail="Task is not open for applications")
    if task.client_id == current_user.id: raise HTTPException(status_code=400, detail="You cannot apply for your own task")
    if db.query(Application).filter(Application.task_id == task_id, Application.worker_id == current_user.id).first():
        raise HTTPException(status_code=400, detail="You already applied for this task")
    worker_name = f"{current_user.first_name or ''} {current_user.last_name or ''}".strip()
    new_app = Application(task_id=task_id, worker_id=current_user.id, worker_name=worker_name,
        worker_email=current_user.email or "", worker_phone=current_user.phone or "",
        client_id=task.client_id, title=task.title or "", category=task.category or "",
        budget=task.budget or "", location=task.location or "", status="APPLIED", applied_at=now_dt())
    db.add(new_app)
    db.commit()
    create_notification(task.client_id, f"{worker_name} applied for your task '{task.title}'.", "APPLICATION", db=db)
    notify_admins(f"{worker_name} applied for task '{task.title}'.", "APPLICATION", db=db)
    return {"message": "Applied successfully"}

@app.post("/tasks/{task_id}/apply")
def apply_for_task_alias(task_id: int, current_user: User = Depends(require_roles(["WORKER", "ADMIN"])), db: Session = Depends(get_db)):
    return apply_for_task(task_id, current_user, db)

@app.get("/worker/applications")
def get_worker_applications(current_user: User = Depends(require_roles(["WORKER", "ADMIN"])), db: Session = Depends(get_db)):
    apps = db.query(Application).filter(Application.worker_id == current_user.id).order_by(Application.applied_at.desc()).all()
    return [serialize_application(a) for a in apps]

@app.get("/tasks/my-applications")
def get_worker_applications_alias(current_user: User = Depends(require_roles(["WORKER", "ADMIN"])), db: Session = Depends(get_db)):
    return get_worker_applications(current_user, db)

@app.get("/worker/assigned-jobs")
def get_assigned_jobs(current_user: User = Depends(require_roles(["WORKER", "ADMIN"])), db: Session = Depends(get_db)):
    tasks = db.query(Task).filter(Task.assigned_worker_id == current_user.id).order_by(Task.created_at.desc()).all()
    result = []
    for task in tasks:
        data = serialize_task(task, include_private=True)
        data["clientName"] = task.owner_name or "Client"
        result.append(data)
    return result

@app.put("/worker/jobs/{task_id}/complete")
def mark_job_complete(task_id: int, current_user: User = Depends(require_roles(["WORKER", "ADMIN"])), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task: raise HTTPException(status_code=404, detail="Task not found")
    if current_user.role != "ADMIN" and task.assigned_worker_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    task.status = "Completed"
    task.completed_at = now_dt()
    db.commit()
    create_notification(task.client_id, f"Task '{task.title}' was marked as completed.", "TASK", db=db)
    return {"message": "Job marked as complete"}


# --- Admin ---
@app.get("/admin/dashboard")
def admin_dashboard(current_user: User = Depends(require_roles(["ADMIN"])), db: Session = Depends(get_db)):
    return {"stats": {
        "totalUsers": db.query(User).count(),
        "totalClients": db.query(User).filter(User.role == "CLIENT").count(),
        "totalWorkers": db.query(User).filter(User.role == "WORKER").count(),
        "totalAdmins": db.query(User).filter(User.role == "ADMIN").count(),
        "totalTasks": db.query(Task).count(),
        "openTasks": db.query(Task).filter(Task.status == "Open").count(),
        "assignedTasks": db.query(Task).filter(Task.status == "Assigned").count(),
        "completedTasks": db.query(Task).filter(Task.status == "Completed").count(),
        "totalApplications": db.query(Application).count(),
    }}

@app.get("/admin/users")
def get_all_users(current_user: User = Depends(require_roles(["ADMIN"])), db: Session = Depends(get_db)):
    return [serialize_user(u) for u in db.query(User).order_by(User.created_at.desc()).all()]

@app.get("/admin/tasks")
def get_all_tasks(current_user: User = Depends(require_roles(["ADMIN"])), db: Session = Depends(get_db)):
    return [serialize_task(t, include_private=True) for t in db.query(Task).order_by(Task.created_at.desc()).all()]

@app.get("/admin/applications")
def get_all_applications(current_user: User = Depends(require_roles(["ADMIN"])), db: Session = Depends(get_db)):
    return [serialize_application(a) for a in db.query(Application).order_by(Application.applied_at.desc()).all()]


# --- Notifications ---
@app.get("/notifications")
def get_notifications(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notifs = db.query(Notification).filter(Notification.user_id == current_user.id).order_by(Notification.created_at.desc()).all()
    return [{"id": str(n.id), "message": n.message or "", "type": n.type or "", "read": n.read or False, "createdAt": n.created_at.isoformat() if n.created_at else ""} for n in notifs]

@app.put("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notif = db.query(Notification).filter(Notification.id == notification_id).first()
    if not notif: raise HTTPException(status_code=404, detail="Notification not found")
    if notif.user_id != current_user.id: raise HTTPException(status_code=403, detail="Access denied")
    notif.read = True
    db.commit()
    return {"message": "Notification marked as read"}


# --- AI ChatBot ---
@app.post("/chat/")
def chat_with_bot(data: ChatRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    message = data.message.strip()
    if not message: raise HTTPException(status_code=400, detail="Message required")
    user_name = f"{current_user.first_name or ''} {current_user.last_name or ''}".strip()
    user_role = current_user.role or "USER"
    if not GROQ_API_KEY or not openai_client:
        return {"reply": get_chat_fallback_reply(message, user_role)}
    try:
        total_users = db.query(User).count()
        total_tasks = db.query(Task).count()
        open_tasks = db.query(Task).filter(Task.status == "Open").count()
        
        system_prompt = (
            "You are the official IWS.LK AI Assistant. "
            "STRICT RULES:\n"
            "1. You must ONLY answer questions related to the IWS.LK service marketplace platform, its features, and its database.\n"
            "2. If a user asks about ANY outside topic (e.g. general knowledge, coding, weather, history, etc.), you MUST refuse and say 'I can only help with topics related to the IWS.LK platform.'\n"
            "3. Do NOT provide coding assistance, general trivia, or anything unrelated to this platform.\n"
            "4. Base your answers on this database context:\n"
            f"- Total Users: {total_users}\n"
            f"- Total Tasks: {total_tasks}\n"
            f"- Open Tasks available: {open_tasks}\n"
        )
        response = openai_client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"User name: {user_name or 'Unknown'}\nUser role: {user_role}\nMessage: {message}"},
            ],
            temperature=0.7, max_tokens=300,
        )
        reply = response.choices[0].message.content
        return {"reply": reply or get_chat_fallback_reply(message, user_role)}
    except Exception as e:
        print("OpenAI chat error:", str(e))
        return {"reply": get_chat_fallback_reply(message, user_role)}


# --- User-to-User Chat ---
@app.post("/chat/send")
def send_message(data: MessageRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        receiver_id = int(data.receiver_id)
        task_id = int(data.task_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ID")
    receiver = db.query(User).filter(User.id == receiver_id).first()
    if not receiver: raise HTTPException(status_code=404, detail="Receiver not found")
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task: raise HTTPException(status_code=404, detail="Task not found")
    uid = current_user.id
    allowed = (current_user.role == "ADMIN" or task.client_id == uid or task.assigned_worker_id == uid or
        db.query(Application).filter(Application.task_id == task_id, Application.worker_id == uid).first() is not None)
    if not allowed: raise HTTPException(status_code=403, detail="Access denied")
    text = data.text.strip()
    if not text: raise HTTPException(status_code=400, detail="Message text required")
    msg = Message(task_id=task_id, sender_id=uid, receiver_id=receiver_id, text=text, created_at=now_dt())
    db.add(msg)
    db.commit()
    sender_name = f"{current_user.first_name or ''} {current_user.last_name or ''}".strip()
    create_notification(receiver_id, f"New message from {sender_name or 'User'}", "CHAT", db=db)
    return {"message": "Message sent successfully"}

@app.get("/chat/{task_id}")
def get_messages(task_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task: raise HTTPException(status_code=404, detail="Task not found")
    uid = current_user.id
    allowed = (current_user.role == "ADMIN" or task.client_id == uid or task.assigned_worker_id == uid or
        db.query(Application).filter(Application.task_id == task_id, Application.worker_id == uid).first() is not None)
    if not allowed: raise HTTPException(status_code=403, detail="Access denied")
    q = db.query(Message).filter(Message.task_id == task_id)
    if current_user.role != "ADMIN":
        q = q.filter(or_(Message.sender_id == uid, Message.receiver_id == uid))
    msgs = q.order_by(Message.created_at.asc()).all()
    return [{"id": str(m.id), "senderId": str(m.sender_id), "receiverId": str(m.receiver_id), "text": m.text, "createdAt": m.created_at.isoformat() if m.created_at else ""} for m in msgs]
