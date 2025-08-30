"""
Authentication Component
Handles user authentication, authorization, and security
"""

import json
import logging
import os
from typing import Dict, List, Optional, Any
from datetime import datetime, timezone, timedelta
import jwt
import hashlib
import secrets

from fastapi import HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

logger = logging.getLogger(__name__)

# Security scheme
security = HTTPBearer()

class User(BaseModel):
    """User model for authentication"""
    user_id: str
    email: Optional[str] = None
    name: Optional[str] = None
    role: str = "user"
    context: Dict[str, Any] = {}
    created_at: datetime
    last_login: Optional[datetime] = None

class UserCredentials(BaseModel):
    """User credentials for login"""
    email: str
    password: str

class UserRegistration(BaseModel):
    """User registration data"""
    email: str
    password: str
    name: str
    company: Optional[str] = None

class AuthManager:
    """
    Authentication and authorization manager
    """
    
    def __init__(self):
        """Initialize the auth manager"""
        # JWT configuration
        self.secret_key = os.getenv('JWT_SECRET_KEY', 'your-secret-key-change-in-production')
        self.algorithm = "HS256"
        self.access_token_expire_minutes = 30
        
        # User storage (in production, use a proper database)
        self.users: Dict[str, User] = {}
        self.user_credentials: Dict[str, str] = {}  # email -> hashed_password
        
        # Session tokens
        self.active_tokens: Dict[str, Dict[str, Any]] = {}
        
        # Initialize with demo users
        self._initialize_demo_users()

    def _initialize_demo_users(self):
        """Initialize demo users for development"""
        demo_users = [
            {
                "user_id": "demo_user_001",
                "email": "demo@example.com",
                "password": "demo123",
                "name": "Demo User",
                "role": "user",
                "context": {
                    "account_type": "premium",
                    "previous_issues": ["billing", "technical"],
                    "preferences": {"language": "en", "timezone": "UTC"}
                }
            },
            {
                "user_id": "admin_user_001",
                "email": "admin@example.com",
                "password": "admin123",
                "name": "Admin User",
                "role": "admin",
                "context": {
                    "account_type": "enterprise",
                    "permissions": ["read", "write", "admin"],
                    "preferences": {"language": "en", "timezone": "UTC"}
                }
            }
        ]
        
        for user_data in demo_users:
            self._create_user(
                user_id=user_data["user_id"],
                email=user_data["email"],
                password=user_data["password"],
                name=user_data["name"],
                role=user_data["role"],
                context=user_data["context"]
            )
        
        logger.info(f"Initialized {len(demo_users)} demo users")

    def _create_user(
        self,
        user_id: str,
        email: str,
        password: str,
        name: str,
        role: str = "user",
        context: Optional[Dict[str, Any]] = None
    ):
        """Create a new user"""
        # Hash password
        hashed_password = self._hash_password(password)
        
        # Store user credentials
        self.user_credentials[email] = hashed_password
        
        # Create user object
        user = User(
            user_id=user_id,
            email=email,
            name=name,
            role=role,
            context=context or {},
            created_at=datetime.now(timezone.utc),
            last_login=None
        )
        
        # Store user
        self.users[user_id] = user
        
        logger.info(f"Created user: {email} with role: {role}")

    def _hash_password(self, password: str) -> str:
        """Hash password using SHA-256"""
        return hashlib.sha256(password.encode()).hexdigest()

    def _verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verify password against hash"""
        return self._hash_password(plain_password) == hashed_password

    def authenticate_user(self, email: str, password: str) -> Optional[User]:
        """Authenticate user with email and password"""
        try:
            # Check if user exists
            if email not in self.user_credentials:
                return None
            
            # Verify password
            hashed_password = self.user_credentials[email]
            if not self._verify_password(password, hashed_password):
                return None
            
            # Find user by email
            user = None
            for u in self.users.values():
                if u.email == email:
                    user = u
                    break
            
            if user:
                # Update last login
                user.last_login = datetime.now(timezone.utc)
                self.users[user.user_id] = user
                
                logger.info(f"User authenticated: {email}")
                return user
            
            return None
            
        except Exception as e:
            logger.error(f"Error authenticating user: {e}")
            return None

    def create_access_token(self, user: User) -> str:
        """Create JWT access token for user"""
        try:
            # Token payload
            payload = {
                "sub": user.user_id,
                "email": user.email,
                "role": user.role,
                "exp": datetime.utcnow() + timedelta(minutes=self.access_token_expire_minutes),
                "iat": datetime.utcnow()
            }
            
            # Create token
            token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
            
            # Store active token
            self.active_tokens[token] = {
                "user_id": user.user_id,
                "expires_at": payload["exp"],
                "created_at": payload["iat"]
            }
            
            logger.info(f"Created access token for user: {user.user_id}")
            return token
            
        except Exception as e:
            logger.error(f"Error creating access token: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not create access token"
            )

    def verify_token(self, token: str) -> Optional[User]:
        """Verify JWT token and return user"""
        try:
            # Check if token is in active tokens
            if token not in self.active_tokens:
                return None
            
            # Verify JWT
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            
            # Check if token has expired
            if datetime.utcnow() > datetime.fromtimestamp(payload["exp"]):
                # Remove expired token
                if token in self.active_tokens:
                    del self.active_tokens[token]
                return None
            
            # Get user
            user_id = payload["sub"]
            user = self.users.get(user_id)
            
            if user:
                logger.info(f"Token verified for user: {user_id}")
                return user
            
            return None
            
        except jwt.ExpiredSignatureError:
            logger.warning("Token expired")
            # Remove expired token
            if token in self.active_tokens:
                del self.active_tokens[token]
            return None
        except jwt.JWTError as e:
            logger.warning(f"Invalid token: {e}")
            return None
        except Exception as e:
            logger.error(f"Error verifying token: {e}")
            return None

    def revoke_token(self, token: str) -> bool:
        """Revoke an active token"""
        try:
            if token in self.active_tokens:
                del self.active_tokens[token]
                logger.info("Token revoked successfully")
                return True
            return False
        except Exception as e:
            logger.error(f"Error revoking token: {e}")
            return False

    def register_user(self, registration: UserRegistration) -> User:
        """Register a new user"""
        try:
            # Check if email already exists
            if registration.email in self.user_credentials:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email already registered"
                )
            
            # Generate user ID
            user_id = f"user_{secrets.token_hex(8)}"
            
            # Create user
            self._create_user(
                user_id=user_id,
                email=registration.email,
                password=registration.password,
                name=registration.name,
                role="user",
                context={
                    "company": registration.company,
                    "preferences": {"language": "en", "timezone": "UTC"}
                }
            )
            
            # Get created user
            user = self.users[user_id]
            
            logger.info(f"User registered successfully: {registration.email}")
            return user
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error registering user: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not register user"
            )

    def update_user_context(self, user_id: str, context_updates: Dict[str, Any]) -> bool:
        """Update user context"""
        try:
            if user_id not in self.users:
                return False
            
            user = self.users[user_id]
            user.context.update(context_updates)
            self.users[user_id] = user
            
            logger.info(f"Updated context for user: {user_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error updating user context: {e}")
            return False

    def get_user_by_id(self, user_id: str) -> Optional[User]:
        """Get user by ID"""
        return self.users.get(user_id)

    def get_user_by_email(self, email: str) -> Optional[User]:
        """Get user by email"""
        for user in self.users.values():
            if user.email == email:
                return user
        return None

    def list_users(self, role: Optional[str] = None) -> List[User]:
        """List users, optionally filtered by role"""
        if role:
            return [user for user in self.users.values() if user.role == role]
        return list(self.users.values())

    def delete_user(self, user_id: str) -> bool:
        """Delete a user"""
        try:
            if user_id not in self.users:
                return False
            
            user = self.users[user_id]
            
            # Remove from credentials
            if user.email in self.user_credentials:
                del self.user_credentials[user.email]
            
            # Remove user
            del self.users[user_id]
            
            # Revoke all tokens for this user
            tokens_to_revoke = [
                token for token, data in self.active_tokens.items()
                if data["user_id"] == user_id
            ]
            for token in tokens_to_revoke:
                self.revoke_token(token)
            
            logger.info(f"Deleted user: {user_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error deleting user: {e}")
            return False

    def change_password(self, user_id: str, old_password: str, new_password: str) -> bool:
        """Change user password"""
        try:
            if user_id not in self.users:
                return False
            
            user = self.users[user_id]
            
            # Verify old password
            if not self._verify_password(old_password, self.user_credentials[user.email]):
                return False
            
            # Update password
            new_hashed_password = self._hash_password(new_password)
            self.user_credentials[user.email] = new_hashed_password
            
            # Revoke all tokens for this user (force re-login)
            tokens_to_revoke = [
                token for token, data in self.active_tokens.items()
                if data["user_id"] == user_id
            ]
            for token in tokens_to_revoke:
                self.revoke_token(token)
            
            logger.info(f"Password changed for user: {user_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error changing password: {e}")
            return False

    def get_auth_statistics(self) -> Dict[str, Any]:
        """Get authentication statistics"""
        try:
            total_users = len(self.users)
            active_tokens = len(self.active_tokens)
            
            # Count users by role
            role_counts = {}
            for user in self.users.values():
                role_counts[user.role] = role_counts.get(user.role, 0) + 1
            
            # Count active sessions
            active_sessions = 0
            for token_data in self.active_tokens.values():
                if datetime.utcnow() < token_data["expires_at"]:
                    active_sessions += 1
            
            return {
                "total_users": total_users,
                "active_tokens": active_tokens,
                "active_sessions": active_sessions,
                "role_distribution": role_counts,
                "token_expiry_minutes": self.access_token_expire_minutes
            }
            
        except Exception as e:
            logger.error(f"Error getting auth statistics: {e}")
            return {"error": str(e)}

# Global auth manager instance
auth_manager = AuthManager()

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> User:
    """Dependency to get current authenticated user"""
    token = credentials.credentials
    user = auth_manager.verify_token(token)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return user

async def get_current_admin_user(current_user: User = Depends(get_current_user)) -> User:
    """Dependency to get current admin user"""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions"
        )
    
    return current_user

def create_user_token(user: User) -> str:
    """Create access token for user"""
    return auth_manager.create_access_token(user)

def authenticate_user_credentials(email: str, password: str) -> Optional[User]:
    """Authenticate user with credentials"""
    return auth_manager.authenticate_user(email, password)

def register_new_user(registration: UserRegistration) -> User:
    """Register a new user"""
    return auth_manager.register_user(registration)
