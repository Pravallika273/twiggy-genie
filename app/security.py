from datetime import datetime, timedelta, timezone
import jwt
from jwt import PyJWTError as JWTError
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from .config import settings
from .db import get_db
from .models import User

import hashlib, hmac, os, base64

def hash_password(value: str) -> str:
    salt=os.urandom(16)
    digest=hashlib.pbkdf2_hmac("sha256",value.encode(),salt,310000)
    return "pbkdf2_sha256$310000$"+base64.urlsafe_b64encode(salt).decode()+"$"+base64.urlsafe_b64encode(digest).decode()

def verify_password(value: str, hashed: str) -> bool:
    try:
        scheme,rounds,salt,digest=hashed.split("$")
        if scheme!="pbkdf2_sha256": return False
        actual=hashlib.pbkdf2_hmac("sha256",value.encode(),base64.urlsafe_b64decode(salt),int(rounds))
        return hmac.compare_digest(base64.urlsafe_b64encode(actual).decode(),digest)
    except Exception: return False
bearer = HTTPBearer(auto_error=False)
ALGORITHM = "HS256"

def issue_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user_id), "iat": now, "exp": now + timedelta(days=14)}, settings.jwt_secret, algorithm=ALGORITHM)

def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not creds or creds.scheme.lower() != "bearer": raise HTTPException(401, "Bearer token required")
    try:
        payload = jwt.decode(creds.credentials, settings.jwt_secret, algorithms=[ALGORITHM])
        uid = int(payload["sub"])
    except (JWTError, KeyError, ValueError): raise HTTPException(401, "Invalid or expired token")
    user = db.get(User, uid)
    if not user: raise HTTPException(401, "User not found")
    return user
