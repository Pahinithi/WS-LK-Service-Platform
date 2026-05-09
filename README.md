# IWS.LK Service Platform

A full-stack service marketplace platform built to connect **clients**, **workers**, and **admins** in Sri Lanka. 

## 🛠️ Tech Stack
- **Frontend**: React, Tailwind CSS, Vite
- **Backend**: FastAPI, Python, JWT Authentication
- **Database**: PostgreSQL
- **AI Assistant**: Groq API (Llama 3)

---

## 🔑 Default Credentials

You can use the following default accounts to explore the different dashboards:

**🏢 Client Account (Client Dashboard)**
- **Email:** `test@client.com`
- **Password:** `password123`
*(Use this to log into the Client dashboard where you can post and manage tasks)*

**👷 Worker Account (Worker Dashboard)**
- **Email:** `test@worker.com`
- **Password:** `password123`
*(Use this to log into the Worker dashboard where you can browse and apply for jobs)*

**👑 Admin Account (Admin Dashboard)**
- **Email:** `admin@iws.lk`
- **Password:** `password123`

---

## ⚙️ Step-by-Step Setup Guide

### 1. Database Setup (PostgreSQL)
Ensure PostgreSQL is installed and running on your system. You will need to create a database named `iws_db` with a `postgres` user.

**For Mac Users (via Homebrew):**
```bash
brew install postgresql@14
brew services start postgresql@14
export PATH="/opt/homebrew/opt/postgresql@14/bin:$PATH"

# Create user and database
createuser -s postgres
createdb -U postgres iws_db
psql -U postgres -d iws_db -c "ALTER USER postgres WITH PASSWORD 'password';"
```

### 2. Backend Setup
Navigate to the `backend` folder, install the dependencies, and configure your environment variables.

```bash
cd backend
pip install -r requirements.txt
```

Create a `.env` file inside the `backend` folder with the following configuration:
```env
# PostgreSQL Connection
DATABASE_URL=postgresql://postgres:password@localhost:5432/iws_db

# JWT Configuration
SECRET_KEY=your_secret_key_here
ALGORITHM=HS256

# Frontend URL
FRONTEND_URL=http://localhost:5173

# AI Chatbot (Groq API)
GROQ_API_KEY=your_groq_api_key_here

# Email Verification (Gmail SMTP)
MAIL_USERNAME=yourgmail@gmail.com
MAIL_PASSWORD=your_google_app_password
MAIL_FROM=yourgmail@gmail.com
```

Start the FastAPI server:
```bash
uvicorn main:app --reload
```
*Backend API will run at: `http://127.0.0.1:8000`*
*Swagger Docs available at: `http://127.0.0.1:8000/docs`*

### 3. Frontend Setup
Open a new terminal window, navigate to the `frontend` folder, install packages, and start the development server.

```bash
cd frontend
npm install
npm run dev
```
*Frontend will run at: `http://localhost:5173`*
