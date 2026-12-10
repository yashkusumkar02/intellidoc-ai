from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.rate_limit import limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.database.session import get_db
from app.models.knowledge_base import KnowledgeBase
from app.models.settings import UserSettings
from app.models.user import User
from app.schemas.auth import TokenResponse, UserLogin, UserRegister, UserResponse, UserUpdate
from app.services.activity_service import log_activity

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def register(request: Request, payload: UserRegister, db: Session = Depends(get_db)):
    """Register a new user account, create default settings and starter knowledge base."""
    normalized_email = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        name=payload.name.strip(),
        email=normalized_email,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Create default user settings
    user_settings = UserSettings(user_id=user.id)
    db.add(user_settings)

    # Create a default General Knowledge Base for seamless onboarding
    default_kb = KnowledgeBase(
        user_id=user.id,
        name="General Knowledge Base",
        description="Default workspace for your uploaded documents.",
    )
    db.add(default_kb)
    db.commit()

    log_activity(
        db,
        user_id=user.id,
        action="user_registered",
        resource_type="user",
        resource_id=user.id,
        details=f"Registered account {user.email}",
    )

    token = create_access_token(subject=user.id)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/login", response_model=TokenResponse)
@limiter.limit("30/minute")
def login(request: Request, payload: UserLogin, db: Session = Depends(get_db)):
    """Authenticate an existing user and return a JWT access token."""
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(subject=user.id)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """Return the currently authenticated user's profile."""
    return current_user


@router.put("/me", response_model=UserResponse)
def update_me(
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update the authenticated user's profile name or email."""
    if payload.email is not None:
        normalized_email = payload.email.strip().lower()
        if normalized_email != current_user.email:
            exists = db.query(User).filter(User.email == normalized_email).first()
            if exists:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email address is already in use.",
                )
            current_user.email = normalized_email

    if payload.name is not None:
        current_user.name = payload.name.strip()

    db.commit()
    db.refresh(current_user)
    return current_user
