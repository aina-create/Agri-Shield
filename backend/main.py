import os
import sqlite3
import hashlib
import hmac
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import jwt, JWTError
from pydantic import BaseModel
from inference_sdk import InferenceHTTPClient

load_dotenv()

APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "agrishield.db"
SECRET_KEY = os.getenv("JWT_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY is missing from backend/.env")
ALGORITHM = "HS256"
TOKEN_MINUTES = int(os.getenv("TOKEN_EXPIRE_MINUTES", "1440"))
MAX_IMAGE_BYTES = 10 * 1024 * 1024

app = FastAPI(title="AgriShield API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
security = HTTPBearer(auto_error=False)

MODEL_IDS = {
    "elephant": os.getenv("ROBOFLOW_ELEPHANT_MODEL"),
    "wild_boar": os.getenv("ROBOFLOW_WILD_BOAR_MODEL"),
    "monkey": os.getenv("ROBOFLOW_MONKEY_MODEL"),
    "deer": os.getenv("ROBOFLOW_DEER_MODEL"),
}

def db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection

def initialize_database():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                password_salt TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS detections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                species TEXT NOT NULL,
                predicted_class TEXT,
                confidence REAL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)

initialize_database()

class RegisterBody(BaseModel):
    name: str
    email: str
    password: str

class LoginBody(BaseModel):
    email: str
    password: str

def hash_password(password: str, salt: Optional[str] = None):
    salt_bytes = bytes.fromhex(salt) if salt else os.urandom(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt_bytes, n=2**14, r=8, p=1)
    return digest.hex(), salt_bytes.hex()

def verify_password(password: str, saved_hash: str, salt: str):
    candidate, _ = hash_password(password, salt)
    return hmac.compare_digest(candidate, saved_hash)

def create_access_token(user_id: int):
    expires = datetime.now(timezone.utc) + timedelta(minutes=TOKEN_MINUTES)
    return jwt.encode({"sub": str(user_id), "exp": expires}, SECRET_KEY, algorithm=ALGORITHM)

def current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if credentials is None:
        raise HTTPException(status_code=401, detail="Sign in required.")
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    with db() as conn:
        user = conn.execute(
            "SELECT id, name, email FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    if not user:
        raise HTTPException(status_code=401, detail="User account not found.")
    return dict(user)

def user_response(user):
    return {"id": user["id"], "name": user["name"], "email": user["email"]}

@app.get("/")
def root():
    return {"message": "AgriShield API is running"}

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterBody):
    name = body.name.strip()
    email = body.email.strip().lower()
    if not name or not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Enter a valid name and email.")
    if len(body.password) < 8:
        raise HTTPException(status_code=400, detail="Password must contain at least 8 characters.")
    password_hash, salt = hash_password(body.password)
    try:
        with db() as conn:
            cursor = conn.execute(
                "INSERT INTO users (name, email, password_hash, password_salt, created_at) VALUES (?, ?, ?, ?, ?)",
                (name, email, password_hash, salt, datetime.now(timezone.utc).isoformat()),
            )
            user_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = {"id": user_id, "name": name, "email": email}
    return {"message": "Account created. You can now sign in.", "user": user}

@app.post("/auth/login")
def login(body: LoginBody):
    email = body.email.strip().lower()
    with db() as conn:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if not user or not verify_password(body.password, user["password_hash"], user["password_salt"]):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    return {
        "access_token": create_access_token(user["id"]),
        "token_type": "bearer",
        "user": user_response(user),
    }

@app.get("/auth/me")
def me(user=Depends(current_user)):
    return user

@app.get("/dashboard/summary")
def dashboard_summary(user=Depends(current_user)):
    with db() as conn:
        total = conn.execute(
            "SELECT COUNT(*) AS count FROM detections WHERE user_id = ?", (user["id"],)
        ).fetchone()["count"]
        recent = conn.execute(
            "SELECT COUNT(*) AS count FROM detections WHERE user_id = ? AND created_at >= ?",
            (user["id"], (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()),
        ).fetchone()["count"]
    return {
        "detections_total": total,
        "detections_last_24_hours": recent,
        "active_alerts": 0,
        "animal_health_percent": None,
        "environment_temperature_c": None,
    }

@app.get("/detections")
def list_detections(user=Depends(current_user)):
    with db() as conn:
        rows = conn.execute(
            """SELECT id, species, predicted_class, confidence, created_at
               FROM detections WHERE user_id = ? ORDER BY id DESC LIMIT 50""",
            (user["id"],),
        ).fetchall()
    return [dict(row) for row in rows]

@app.post("/detection/identify")
async def identify_animal(
    species: str = Form(...),
    image: UploadFile = File(...),
    user=Depends(current_user),
):
    species_key = species.strip().lower()
    if species_key not in MODEL_IDS:
        raise HTTPException(status_code=400, detail="Choose elephant, wild boar, monkey or deer.")
    model_id = MODEL_IDS[species_key]
    api_key = os.getenv("ROBOFLOW_API_KEY")
    if not api_key or not model_id:
        raise HTTPException(
            status_code=503,
            detail=f"Roboflow configuration missing for {species_key}. Check backend/.env.",
        )
    if image.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(status_code=415, detail="Upload a JPG, PNG or WEBP image.")
    contents = await image.read()
    if not contents:
        raise HTTPException(status_code=400, detail="The uploaded image is empty.")
    if len(contents) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image must be 10 MB or smaller.")

    suffix = Path(image.filename or "upload.jpg").suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
        suffix = ".jpg"

    try:
        client = InferenceHTTPClient(
            api_url=os.getenv("ROBOFLOW_API_URL", "https://serverless.roboflow.com"),
            api_key=api_key,
        )
        with tempfile.NamedTemporaryFile(suffix=suffix) as temp:
            temp.write(contents)
            temp.flush()
            result = client.infer(temp.name, model_id=model_id)
    except Exception as exc:
        # Do not expose API keys or provider internals to the browser.
        raise HTTPException(status_code=502, detail="Roboflow inference failed. Check the model ID, API key and backend logs.") from exc

    predictions = result.get("predictions", []) if isinstance(result, dict) else []
    if predictions:
        best = max(predictions, key=lambda item: float(item.get("confidence", 0)))
        predicted_class = str(best.get("class", species_key))
        confidence = float(best.get("confidence", 0))
        confidence_percent = round(confidence * 100, 2)
    else:
        predicted_class = "No animal detected"
        confidence = 0.0
        confidence_percent = 0.0

    created_at = datetime.now(timezone.utc).isoformat()
    with db() as conn:
        cursor = conn.execute(
            """INSERT INTO detections
               (user_id, species, predicted_class, confidence, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (user["id"], species_key, predicted_class, confidence, created_at),
        )
        detection_id = cursor.lastrowid

    return {
        "id": detection_id,
        "selected_model": species_key,
        "species": predicted_class,
        "confidence": confidence_percent,
        "detected": bool(predictions),
        "created_at": created_at,
        "raw_prediction_count": len(predictions),
    }
