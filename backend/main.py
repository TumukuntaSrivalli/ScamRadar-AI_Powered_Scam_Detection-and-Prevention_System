import os
import re
import base64
import json
import hmac
import hashlib
import time
from fastapi import FastAPI, HTTPException, UploadFile, File, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional, List
from openai import OpenAI
from dotenv import load_dotenv

from database import init_db, register_user, login_user, save_report, get_reports_by_user, get_all_reports, get_report_owner, delete_report

load_dotenv()

# Security configuration from environment (no weak built-in defaults)
JWT_SECRET = os.getenv("JWT_SECRET", "").strip()
JWT_EXPIRE_SECONDS = int(os.getenv("JWT_EXPIRE_MINUTES", "60")) * 60
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()

def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)

def _require_jwt_secret() -> str:
    if not JWT_SECRET:
        raise HTTPException(
            status_code=500,
            detail="Server authentication is not configured (missing JWT_SECRET environment variable)."
        )
    return JWT_SECRET

def create_access_token(sub: str, role: str) -> str:
    secret = _require_jwt_secret()
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    payload = _b64url_encode(json.dumps({
        "sub": sub,
        "role": role,
        "exp": int(time.time()) + JWT_EXPIRE_SECONDS
    }, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = _b64url_encode(hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"

def decode_access_token(token: str) -> dict:
    secret = _require_jwt_secret()
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(status_code=401, detail="Invalid authentication token.")
    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = _b64url_encode(hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest())
    if not hmac.compare_digest(sig_b64, expected_sig):
        raise HTTPException(status_code=401, detail="Invalid authentication token.")
    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid authentication token payload.")
    if payload.get("exp", 0) < int(time.time()):
        raise HTTPException(status_code=401, detail="Authentication token has expired.")
    return payload

def get_current_user(authorization: Optional[str] = Header(default=None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Authentication required.")
    token = authorization.split(" ", 1)[1].strip()
    return decode_access_token(token)

def require_admin(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required.")
    if ADMIN_EMAIL and (current_user.get("sub") or "").lower() != ADMIN_EMAIL:
        raise HTTPException(status_code=403, detail="Admin access required.")
    return current_user

app = FastAPI(title="ScamRadar AI Backend", version="2.0.0")

# Resolve static frontend distribution directory
possible_dist_dirs = [
    os.path.abspath(os.path.join(os.path.dirname(__file__), "dist")),
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")),
    os.path.abspath(os.path.join(os.path.dirname(__file__), "frontend", "dist")),
]
FRONTEND_DIST = next((d for d in possible_dist_dirs if os.path.exists(d)), None)

if FRONTEND_DIST and os.path.exists(os.path.join(FRONTEND_DIST, "assets")):
    app.mount("/assets", StaticFiles(directory=os.path.join(FRONTEND_DIST, "assets")), name="assets")

# Restrict CORS to explicitly configured origins (no wildcard with credentials)
default_cors_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
cors_env = os.getenv("CORS_ORIGINS", "").strip()
allowed_origins = [o.strip().rstrip("/") for o in cors_env.split(",") if o.strip()] if cors_env else default_cors_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

@app.on_event("startup")
def on_startup():
    """Initialize MySQL / Database tables on server start."""
    init_db()

# OpenRouter / Gemini API client setup
api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
ai_client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=api_key
) if api_key else None

# Pydantic Schemas
class RegisterSchema(BaseModel):
    name: str
    email: str
    password: str

class LoginSchema(BaseModel):
    email: str
    password: str

class ChatSchema(BaseModel):
    message: str

class ReportSaveSchema(BaseModel):
    id: str
    user_email: str
    file_name: str
    file_type: str
    is_scam: bool
    confidence_score: Optional[int] = None
    category: str
    explanation: Optional[str] = ""
    red_flags: Optional[List[str]] = []
    transcript: Optional[str] = ""
    recommendations: List[str]

# Root welcome & health checks
@app.get("/")
def root_endpoint():
    if FRONTEND_DIST:
        index_file = os.path.join(FRONTEND_DIST, "index.html")
        if os.path.isfile(index_file):
            return FileResponse(index_file)
    return {
        "status": "online",
        "service": "ScamRadar AI Backend API",
        "version": "2.0.0",
        "docs": "/docs",
        "health": "/api/health"
    }

@app.get("/logo.jpg")
def serve_logo():
    if FRONTEND_DIST:
        logo_path = os.path.join(FRONTEND_DIST, "logo.jpg")
        if os.path.isfile(logo_path):
            return FileResponse(logo_path)
    root_logo = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "logo.jpg"))
    if os.path.isfile(root_logo):
        return FileResponse(root_logo)
    raise HTTPException(status_code=404, detail="Logo not found")

@app.get("/api/health")
def health_check():
    return {"status": "ok", "message": "ScamRadar FastAPI backend is running live"}

@app.get("/api/db/status")
def db_status():
    from database import get_db_connection
    db_type, conn = get_db_connection()
    conn.close()
    return {"db_engine": db_type, "status": "connected"}

# User Authentication API Endpoints
EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")

def is_valid_email(email: str) -> bool:
    """Validate email address format using standard regex."""
    if not email:
        return False
    return bool(EMAIL_REGEX.match(email.strip()))

def validate_password_strength(password: str) -> tuple[bool, str]:
    """Validate password length and character requirements."""
    cleaned = password.strip()
    if len(cleaned) < 6:
        return False, "Password must be at least 6 characters long."
    if not (re.search(r"[A-Za-z]", cleaned) and re.search(r"[0-9]", cleaned)):
        return False, "Password must contain both letters and numbers."
    return True, ""

@app.post("/api/auth/register")
def register_endpoint(user: RegisterSchema):
    if not user.email or not user.email.strip() or not user.password or not user.password.strip() or not user.name or not user.name.strip():
        raise HTTPException(status_code=400, detail="Name, email, and password are required.")
    
    clean_email = user.email.strip().lower()
    clean_password = user.password.strip()

    # Email format validation
    if not is_valid_email(clean_email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address (e.g. name@example.com).")

    # Password validation
    is_valid_pwd, pwd_error = validate_password_strength(clean_password)
    if not is_valid_pwd:
        raise HTTPException(status_code=400, detail=pwd_error)

    if ADMIN_EMAIL and clean_email == ADMIN_EMAIL:
        raise HTTPException(
            status_code=403, 
            detail="Administrator accounts cannot be registered publicly."
        )

    success, msg = register_user(user.name.strip(), clean_email, clean_password, "user")
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    
    return {"status": "success", "message": msg, "user": {"name": user.name.strip(), "email": clean_email, "role": "user"}}

@app.post("/api/auth/login")
def login_endpoint(user: LoginSchema):
    if not user.email or not user.email.strip() or not user.password or not user.password.strip():
        raise HTTPException(status_code=400, detail="Email and password are required.")

    clean_email = user.email.strip().lower()
    clean_password = user.password.strip()

    # Email format validation
    if not is_valid_email(clean_email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    success, msg, user_data = login_user(clean_email, clean_password)
    if not success:
        raise HTTPException(status_code=401, detail=msg)

    access_token = create_access_token(sub=user_data["email"], role=user_data["role"])
    return {
        "status": "success",
        "message": msg,
        "access_token": access_token,
        "token_type": "bearer",
        "user": user_data
    }

def normalize_estimated_score(raw_score) -> Optional[int]:
    """Return the model's real estimated score clamped only to valid 0..100 bounds, or None if missing."""
    if raw_score is None:
        return None
    try:
        return min(100, max(0, int(round(float(raw_score)))))
    except (TypeError, ValueError):
        return None

def get_image_mime_type(filename: str, content_type: Optional[str] = None) -> str:
    if content_type and "image" in content_type:
        return content_type
    ext = (filename or "").split(".")[-1].lower()
    mapping = {
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "webp": "image/webp"
    }
    return mapping.get(ext, "image/png")

def get_audio_mime_type(filename: str, content_type: Optional[str] = None) -> str:
    if content_type and "audio" in content_type:
        return content_type
    ext = (filename or "").split(".")[-1].lower()
    mapping = {
        "mp3": "audio/mp3",
        "wav": "audio/wav",
        "m4a": "audio/mp4",
        "ogg": "audio/ogg",
        "webm": "audio/webm",
        "aac": "audio/aac",
        "flac": "audio/flac"
    }
    return mapping.get(ext, "audio/wav")

# Image Threat Analysis API Endpoint
@app.post("/api/analyze/image")
async def analyze_image_endpoint(file: UploadFile = File(...)):
    if not ai_client:
        raise HTTPException(
            status_code=503,
            detail="Analysis unavailable. The AI service is not configured on the server."
        )
    try:
        image_bytes = await file.read()
        base64_image = base64.b64encode(image_bytes).decode('utf-8')
        mime_type = get_image_mime_type(file.filename, file.content_type)

        prompt_text = (
            "You are ScamRadar AI, a cybersecurity and fraud analysis system.\n"
            "Carefully inspect the provided chat screenshot, email, payment screen, or message to estimate whether it looks like a SCAM or SAFE/BENIGN.\n\n"
            "DETECTION & THREAT CLASSIFICATION GUIDELINES:\n"
            "1. ACCURACY & CATEGORIZATION:\n"
            "   - If the image shows signs of corporate brand impersonation (e.g., PayPal, Netflix, Amazon, Microsoft, Apple, Banks), "
            "alleged account limitations or suspensions, urgent countdowns, credential confirmation links, fake QR/UPI requests, "
            "Digital Arrest or police notices, job/Telegram deposit tasks, or lottery winnings -> 'is_scam' should be TRUE.\n"
            "   - 'category' should be a specific threat type (e.g., 'Brand Impersonation & Phishing', 'Digital Arrest Impersonation', 'Suspicious UPI QR Payment Request').\n"
            "   - If the image appears to be normal friendly conversation, casual social chat, or benign correspondence -> 'is_scam' should be FALSE, "
            "and 'category' should be 'Safe - Normal Conversation / Benign Correspondence'.\n\n"
            "2. ESTIMATED RISK SCORE:\n"
            "   - Provide your honest estimated risk score as an integer from 0 to 100 (higher = higher likelihood of scam). "
            "Do not force scores into extreme ranges; reflect genuine uncertainty when present.\n\n"
            "3. REPORT DETAILS:\n"
            "   - 'explanation': Provide a clear analysis (3 to 5 sentences) explaining what you observed in the image, any manipulation tactics, and why you reached this assessment.\n"
            "   - 'red_flags': An array of specific threat indicators actually visible in the image (empty array if none).\n"
            "   - 'recommendations': An array of practical, actionable safety steps.\n\n"
            "Return strictly valid JSON matching this structure without any markdown formatting:\n"
            "{\n"
            '  "is_scam": boolean,\n'
            '  "confidence_score": integer (0 to 100),\n'
            '  "category": string,\n'
            '  "explanation": string,\n'
            '  "red_flags": string[],\n'
            '  "recommendations": string[]\n'
            "}"
        )

        models_to_try = [
            "google/gemini-2.5-flash",
            "google/gemini-2.5-flash-lite",
            "openai/gpt-4o-mini"
        ]

        analysis_result = None
        for m in models_to_try:
            try:
                response = ai_client.chat.completions.create(
                    model=m,
                    max_tokens=900,
                    timeout=28,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt_text},
                                {
                                    "type": "image_url",
                                    "image_url": {
                                        "url": f"data:{mime_type};base64,{base64_image}"
                                    }
                                }
                            ]
                        }
                    ]
                )
                raw_text = (response.choices[0].message.content or "").strip()
                cleaned_json = raw_text.replace("```json", "").replace("```", "").strip()
                if "{" in cleaned_json and "}" in cleaned_json:
                    start_idx = cleaned_json.find("{")
                    end_idx = cleaned_json.rfind("}") + 1
                    cleaned_json = cleaned_json[start_idx:end_idx]
                
                parsed = json.loads(cleaned_json)
                if "is_scam" in parsed:
                    parsed["is_scam"] = bool(parsed["is_scam"])
                    parsed["confidence_score"] = normalize_estimated_score(parsed.get("confidence_score"))
                    if not isinstance(parsed.get("red_flags"), list):
                        parsed["red_flags"] = []
                    if not isinstance(parsed.get("recommendations"), list):
                        parsed["recommendations"] = []
                    analysis_result = parsed
                    break
            except Exception as model_err:
                print(f"[IMAGE MODEL {m} ATTEMPT ERROR]: {model_err}")
                continue

        if analysis_result:
            return {"status": "success", "analysis": analysis_result}

        raise HTTPException(
            status_code=503,
            detail="Analysis unavailable. The AI service could not analyze this image right now. Please try again later."
        )

    except HTTPException:
        raise
    except Exception as e:
        print(f"[IMAGE ENDPOINT ERROR]: {str(e)}")
        raise HTTPException(
            status_code=503,
            detail="Analysis unavailable. An unexpected error occurred while processing the image."
        )

# Audio Threat Analysis API Endpoint
@app.post("/api/analyze/audio")
async def analyze_audio_endpoint(file: UploadFile = File(...)):
    if not ai_client:
        raise HTTPException(
            status_code=503,
            detail="Analysis unavailable. The AI service is not configured on the server."
        )
    try:
        audio_bytes = await file.read()
        base64_audio = base64.b64encode(audio_bytes).decode('utf-8')
        mime_type = get_audio_mime_type(file.filename, file.content_type)

        prompt_text = (
            "You are ScamRadar AI, a cybersecurity and audio fraud analysis system.\n"
            "Carefully listen to and analyze the content of this call recording or voice note.\n"
            "Note: Do NOT claim to perform acoustic deepfake or voice-clone detection; evaluate only the spoken content, urgency cues, and reported claims.\n\n"
            "TASKS:\n"
            "1. TRANSCRIBE: Provide an accurate verbatim transcript of what was spoken (or '[No speech detected]' if silent/unintelligible).\n"
            "2. ASSESSMENT:\n"
            "   - If the speech involves Telecom SIM deactivation threats, fake TRAI/police/customs calls, digital arrest, "
            "emergency impersonation extortion demands, bank/UPI fraud, or lottery scams -> 'is_scam' should be TRUE.\n"
            "   - If it is a normal casual phone call, friendly voice note, or legitimate conversation -> 'is_scam' should be FALSE.\n\n"
            "3. ESTIMATED RISK SCORE:\n"
            "   - Provide your honest estimated risk score as an integer from 0 to 100 (higher = higher likelihood of scam). "
            "Do not force scores into extreme ranges; reflect genuine uncertainty when present.\n\n"
            "4. REPORT DETAILS:\n"
            "   - 'explanation': Provide a clear analysis (3 to 5 sentences) explaining the spoken content, any pressure tactics, and risk reasoning.\n"
            "   - 'red_flags': An array of specific threat indicators actually heard in the audio (empty array if none).\n"
            "   - 'recommendations': An array of practical, actionable safety steps.\n\n"
            "Return strictly valid JSON matching this schema without markdown formatting:\n"
            "{\n"
            '  "transcript": string,\n'
            '  "analysis": {\n'
            '    "is_scam": boolean,\n'
            '    "confidence_score": integer (0 to 100),\n'
            '    "category": string,\n'
            '    "explanation": string,\n'
            '    "red_flags": string[],\n'
            '    "recommendations": string[]\n'
            '  }\n'
            "}"
        )

        models_to_try = [
            "google/gemini-2.5-flash",
            "google/gemini-2.5-flash-lite"
        ]

        audio_result = None
        for m in models_to_try:
            try:
                response = ai_client.chat.completions.create(
                    model=m,
                    max_tokens=900,
                    timeout=30,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt_text},
                                {
                                    "type": "image_url",
                                    "image_url": {
                                        "url": f"data:{mime_type};base64,{base64_audio}"
                                    }
                                }
                            ]
                        }
                    ]
                )
                raw_text = (response.choices[0].message.content or "").strip()
                cleaned_json = raw_text.replace("```json", "").replace("```", "").strip()
                if "{" in cleaned_json and "}" in cleaned_json:
                    start_idx = cleaned_json.find("{")
                    end_idx = cleaned_json.rfind("}") + 1
                    cleaned_json = cleaned_json[start_idx:end_idx]

                parsed = json.loads(cleaned_json)
                if "analysis" in parsed and "is_scam" in parsed["analysis"]:
                    analysis = parsed["analysis"]
                    analysis["is_scam"] = bool(analysis["is_scam"])
                    analysis["confidence_score"] = normalize_estimated_score(analysis.get("confidence_score"))
                    if not isinstance(analysis.get("red_flags"), list):
                        analysis["red_flags"] = []
                    if not isinstance(analysis.get("recommendations"), list):
                        analysis["recommendations"] = []

                    audio_result = {
                        "transcript": parsed.get("transcript", ""),
                        "analysis": analysis
                    }
                    break
            except Exception as model_err:
                print(f"[AUDIO MODEL {m} ATTEMPT ERROR]: {model_err}")
                continue

        if audio_result:
            return {
                "status": "success",
                "transcript": audio_result["transcript"],
                "analysis": audio_result["analysis"]
            }

        raise HTTPException(
            status_code=503,
            detail="Analysis unavailable. The AI service could not transcribe or analyze this audio right now. Please try again later."
        )

    except HTTPException:
        raise
    except Exception as e:
        print(f"[AUDIO ENDPOINT ERROR]: {str(e)}")
        raise HTTPException(
            status_code=503,
            detail="Analysis unavailable. An unexpected error occurred while processing the audio."
        )

# AI Chatbot API Endpoint
@app.post("/api/analyze/chat")
async def chat_endpoint(request: ChatSchema):
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    if not ai_client:
        raise HTTPException(
            status_code=503,
            detail="Chat assistant is currently unavailable."
        )

    models_to_try = ["google/gemini-2.5-flash", "google/gemini-2.0-flash-001"]
    for m in models_to_try:
        try:
            response = ai_client.chat.completions.create(
                model=m,
                max_tokens=600,
                timeout=12,
                messages=[
                    {"role": "system", "content": "You are ScamRadar AI, a cybersecurity assistant integrated into the ScamRadar platform."},
                    {"role": "user", "content": request.message}
                ]
            )
            msg_content = response.choices[0].message.content
            if msg_content:
                return {"status": "success", "reply": msg_content}
        except Exception:
            continue

    raise HTTPException(
        status_code=503,
        detail="Chat assistant is currently unavailable. Please try again later."
    )

# Reports Management API Endpoints (authenticated)
@app.post("/api/reports/save")
def save_report_endpoint(report: ReportSaveSchema, current_user: dict = Depends(get_current_user)):
    report_data = report.dict()
    # Always bind saved report to the authenticated user's email
    report_data["user_email"] = current_user.get("sub", report_data["user_email"])
    save_report(report_data)
    return {"status": "success", "message": "Report saved to database"}

@app.get("/api/reports")
def get_all_reports_endpoint(_admin: dict = Depends(require_admin)):
    reports = get_all_reports()
    return {"status": "success", "count": len(reports), "reports": reports}

@app.get("/api/reports/{user_email}")
def get_user_reports_endpoint(user_email: str, current_user: dict = Depends(get_current_user)):
    requester_email = (current_user.get("sub") or "").lower()
    if requester_email != user_email.strip().lower() and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to view another user's reports.")
    reports = get_reports_by_user(user_email)
    return {"status": "success", "reports": reports}

@app.delete("/api/reports/{report_id}")
def delete_report_endpoint(report_id: str, current_user: dict = Depends(get_current_user)):
    owner = get_report_owner(report_id)
    if not owner:
        raise HTTPException(status_code=404, detail="Report not found.")
    requester_email = (current_user.get("sub") or "").lower()
    if requester_email != owner.lower() and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to delete this report.")
    delete_report(report_id)
    return {"status": "success", "message": "Report deleted"}

# SPA fallback for all frontend client routes
@app.get("/{full_path:path}")
def serve_frontend_spa(full_path: str):
    if full_path.startswith("api/") or full_path in ["docs", "redoc", "openapi.json"]:
        raise HTTPException(status_code=404, detail="API endpoint not found")
    
    if FRONTEND_DIST:
        direct_file = os.path.join(FRONTEND_DIST, full_path)
        if os.path.isfile(direct_file):
            return FileResponse(direct_file)
        
        index_file = os.path.join(FRONTEND_DIST, "index.html")
        if os.path.isfile(index_file):
            return FileResponse(index_file)

    raise HTTPException(status_code=404, detail="Page not found")