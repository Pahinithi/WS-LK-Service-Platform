import bcrypt
from datetime import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models import User

engine = create_engine("postgresql://postgres:password@localhost:5432/iws_db")
Session = sessionmaker(bind=engine)
session = Session()

if not session.query(User).filter_by(email="admin@iws.lk").first():
    hashed = bcrypt.hashpw("admin123".encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    admin = User(
        first_name="Super",
        last_name="Admin",
        email="admin@iws.lk",
        password=hashed,
        role="ADMIN",
        status="Active",
        email_verified=True,
        created_at=datetime.utcnow()
    )
    session.add(admin)
    session.commit()
    print("Admin user created successfully!")
else:
    print("Admin user already exists!")
