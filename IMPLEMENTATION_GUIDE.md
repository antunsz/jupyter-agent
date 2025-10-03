# 🛠️ Implementation Guide: React + FastAPI Refactor

This guide provides step-by-step instructions for implementing the refactor from Gradio to React + FastAPI.

## 🎯 Quick Start

### Option 1: Start with Backend (Recommended)
```bash
# Create backend directory
mkdir -p backend/app
cd backend

# Initialize FastAPI project
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install fastapi uvicorn sqlalchemy psycopg2-binary python-jose passlib pydantic-settings
pip freeze > requirements.txt

# Start development
uvicorn app.main:app --reload
```

### Option 2: Start with Frontend
```bash
# Create frontend with Vite
npm create vite@latest frontend -- --template react-ts
cd frontend
npm install

# Install dependencies
npm install react-router-dom zustand @tanstack/react-query axios
npm install -D tailwindcss postcss autoprefixer
npx tailwindcss init -p

# Install shadcn/ui
npx shadcn-ui@latest init

# Start development
npm run dev
```

---

## 📋 Phase-by-Phase Implementation

## Phase 1: Backend Foundation (Days 1-5)

### Day 1: Project Setup

**1. Create Backend Structure**
```bash
mkdir -p backend/app/{api,models,core,services,utils}
touch backend/app/__init__.py
touch backend/app/main.py
```

**2. Create `backend/app/main.py`**
```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Jupyter Agent API",
    description="AI-powered data analysis platform",
    version="2.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # Vite dev server
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": "2.0.0"}

@app.get("/")
async def root():
    return {"message": "Jupyter Agent API"}
```

**3. Test Basic Setup**
```bash
cd backend
uvicorn app.main:app --reload
# Visit http://localhost:8000/docs
```

### Day 2: Database Models

**1. Copy existing models**
```bash
# Copy from existing codebase
cp ../jupyter-agent/models.py backend/app/models/db_models.py
cp ../jupyter-agent/database.py backend/app/core/database.py
```

**2. Create Pydantic Schemas (`backend/app/models/schemas.py`)**
```python
from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List
from datetime import datetime
import uuid

# User schemas
class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)

class UserCreate(UserBase):
    password: str = Field(..., min_length=6)

class UserResponse(UserBase):
    id: uuid.UUID
    created_at: datetime
    is_active: bool
    
    class Config:
        from_attributes = True

# Authentication schemas
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class TokenData(BaseModel):
    username: Optional[str] = None

# Workspace schemas
class WorkspaceBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    color: Optional[str] = "default"

class WorkspaceCreate(WorkspaceBase):
    pass

class WorkspaceUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    color: Optional[str] = None

class WorkspaceResponse(WorkspaceBase):
    id: uuid.UUID
    owner_username: str
    created_at: datetime
    updated_at: datetime
    notebook_count: int = 0
    
    class Config:
        from_attributes = True

# Notebook schemas
class NotebookBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)

class NotebookCreate(NotebookBase):
    pass

class NotebookResponse(NotebookBase):
    id: uuid.UUID
    workspace_id: uuid.UUID
    file_path: str
    created_at: datetime
    updated_at: datetime
    last_accessed: Optional[datetime] = None
    
    class Config:
        from_attributes = True

# Credential schemas
class CredentialBase(BaseModel):
    name: str
    provider: str
    api_key: str
    base_url: Optional[str] = None

class CredentialCreate(CredentialBase):
    pass

class CredentialResponse(BaseModel):
    id: uuid.UUID
    name: str
    provider: str
    base_url: Optional[str] = None
    is_default: bool
    created_at: datetime
    
    # Don't expose api_key in response
    class Config:
        from_attributes = True
```

### Day 3: Authentication

**1. Create Security Utils (`backend/app/utils/security.py`)**
```python
from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
from passlib.context import CryptContext
import os

SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 hours

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def decode_access_token(token: str):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        return None
```

**2. Create Auth Dependencies (`backend/app/dependencies.py`)**
```python
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.core.database import get_db_manager
from app.utils.security import decode_access_token
from app.models.db_models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/auth/login")

def get_db():
    db_manager = get_db_manager()
    with db_manager.get_session() as session:
        yield session

async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    payload = decode_access_token(token)
    if payload is None:
        raise credentials_exception
    
    username: str = payload.get("sub")
    if username is None:
        raise credentials_exception
    
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise credentials_exception
    
    return user
```

**3. Create Auth Routes (`backend/app/api/auth.py`)**
```python
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from app.dependencies import get_db, get_current_user
from app.models import schemas
from app.models.db_models import User
from app.utils.security import (
    verify_password,
    get_password_hash,
    create_access_token
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

@router.post("/register", response_model=schemas.UserResponse)
async def register(
    user_data: schemas.UserCreate,
    db: Session = Depends(get_db)
):
    # Check if user exists
    existing_user = db.query(User).filter(
        User.username == user_data.username
    ).first()
    
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered"
        )
    
    # Create new user
    hashed_password = get_password_hash(user_data.password)
    new_user = User(
        username=user_data.username,
        password_hash=hashed_password
    )
    
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    return new_user

@router.post("/login", response_model=schemas.Token)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    # Find user
    user = db.query(User).filter(
        User.username == form_data.username
    ).first()
    
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Create access token
    access_token = create_access_token(data={"sub": user.username})
    
    # Update last login
    user.last_login = datetime.utcnow()
    db.commit()
    
    return {"access_token": access_token, "token_type": "bearer"}

@router.get("/me", response_model=schemas.UserResponse)
async def get_current_user_info(
    current_user: User = Depends(get_current_user)
):
    return current_user

@router.post("/logout")
async def logout(current_user: User = Depends(get_current_user)):
    # In a real implementation, you might want to blacklist the token
    return {"message": "Successfully logged out"}
```

**4. Register Routes in Main App (`backend/app/main.py`)**
```python
from app.api import auth

app.include_router(auth.router)
```

### Day 4: Workspace & Notebook Routes

**Create `backend/app/api/workspaces.py`**
```python
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List
from app.dependencies import get_db, get_current_user
from app.models import schemas
from app.models.db_models import User, Workspace, Notebook
import uuid

router = APIRouter(prefix="/api/workspaces", tags=["Workspaces"])

@router.get("", response_model=List[schemas.WorkspaceResponse])
async def list_workspaces(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    workspaces = db.query(Workspace).filter(
        Workspace.owner_id == current_user.id
    ).all()
    
    # Add notebook count
    result = []
    for ws in workspaces:
        ws_dict = {
            "id": ws.id,
            "name": ws.name,
            "description": ws.description,
            "color": ws.color,
            "owner_username": ws.owner_username,
            "created_at": ws.created_at,
            "updated_at": ws.updated_at,
            "notebook_count": len(ws.notebooks)
        }
        result.append(schemas.WorkspaceResponse(**ws_dict))
    
    return result

@router.post("", response_model=schemas.WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    workspace_data: schemas.WorkspaceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    new_workspace = Workspace(
        name=workspace_data.name,
        description=workspace_data.description,
        color=workspace_data.color or "default",
        owner_id=current_user.id,
        owner_username=current_user.username
    )
    
    db.add(new_workspace)
    db.commit()
    db.refresh(new_workspace)
    
    return schemas.WorkspaceResponse(
        **new_workspace.__dict__,
        notebook_count=0
    )

@router.get("/{workspace_id}", response_model=schemas.WorkspaceResponse)
async def get_workspace(
    workspace_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    workspace = db.query(Workspace).filter(
        Workspace.id == workspace_id,
        Workspace.owner_id == current_user.id
    ).first()
    
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found"
        )
    
    return schemas.WorkspaceResponse(
        **workspace.__dict__,
        notebook_count=len(workspace.notebooks)
    )

@router.patch("/{workspace_id}", response_model=schemas.WorkspaceResponse)
async def update_workspace(
    workspace_id: uuid.UUID,
    workspace_data: schemas.WorkspaceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    workspace = db.query(Workspace).filter(
        Workspace.id == workspace_id,
        Workspace.owner_id == current_user.id
    ).first()
    
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found"
        )
    
    # Update fields
    if workspace_data.name is not None:
        workspace.name = workspace_data.name
    if workspace_data.description is not None:
        workspace.description = workspace_data.description
    if workspace_data.color is not None:
        workspace.color = workspace_data.color
    
    db.commit()
    db.refresh(workspace)
    
    return schemas.WorkspaceResponse(
        **workspace.__dict__,
        notebook_count=len(workspace.notebooks)
    )

@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_workspace(
    workspace_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    workspace = db.query(Workspace).filter(
        Workspace.id == workspace_id,
        Workspace.owner_id == current_user.id
    ).first()
    
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found"
        )
    
    db.delete(workspace)
    db.commit()
    
    return None
```

**Register in main app**

### Day 5: Testing Backend

Create `backend/tests/test_auth.py`:
```python
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_register():
    response = client.post(
        "/api/auth/register",
        json={"username": "testuser", "password": "testpass123"}
    )
    assert response.status_code == 200
    assert "id" in response.json()

def test_login():
    # First register
    client.post(
        "/api/auth/register",
        json={"username": "logintest", "password": "testpass123"}
    )
    
    # Then login
    response = client.post(
        "/api/auth/login",
        data={"username": "logintest", "password": "testpass123"}
    )
    assert response.status_code == 200
    assert "access_token" in response.json()
```

Run tests:
```bash
pip install pytest pytest-asyncio httpx
pytest backend/tests/
```

---

## Phase 2-3: Complete Backend (Days 6-15)

Continue with:
- Notebook endpoints
- Credential management endpoints
- AI agent execution endpoint
- WebSocket implementation

See REFACTOR_PLAN.md for detailed specifications.

---

## Phase 4: Frontend Foundation (Days 16-20)

### Day 16: React Project Setup

```bash
npm create vite@latest frontend -- --template react-ts
cd frontend
npm install

# Install core dependencies
npm install react-router-dom zustand @tanstack/react-query axios
npm install clsx tailwind-merge class-variance-authority
npm install lucide-react

# Install dev dependencies
npm install -D tailwindcss postcss autoprefixer
npm install -D @types/node

# Initialize Tailwind
npx tailwindcss init -p
```

**Configure `tailwind.config.js`**:
```javascript
/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ["class"],
  content: [
    './pages/**/*.{ts,tsx}',
    './components/**/*.{ts,tsx}',
    './app/**/*.{ts,tsx}',
    './src/**/*.{ts,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        border: "hsl(var(--border))",
        input: "hsl(var(--input))",
        ring: "hsl(var(--ring))",
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        primary: {
          DEFAULT: "hsl(var(--primary))",
          foreground: "hsl(var(--primary-foreground))",
        },
        // Add more colors...
      },
    },
  },
  plugins: [],
}
```

**Setup shadcn/ui**:
```bash
npx shadcn-ui@latest init
npx shadcn-ui@latest add button
npx shadcn-ui@latest add card
npx shadcn-ui@latest add input
npx shadcn-ui@latest add label
npx shadcn-ui@latest add dialog
npx shadcn-ui@latest add toast
```

### Day 17: Setup Routing & Auth

**Create `src/lib/api.ts`**:
```typescript
import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export const api = axios.create({
  baseURL: API_BASE_URL,
});

// Add auth token to requests
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Auth API
export const authAPI = {
  login: async (username: string, password: string) => {
    const formData = new FormData();
    formData.append('username', username);
    formData.append('password', password);
    
    const response = await api.post('/api/auth/login', formData);
    return response.data;
  },
  
  register: async (username: string, password: string) => {
    const response = await api.post('/api/auth/register', {
      username,
      password,
    });
    return response.data;
  },
  
  getCurrentUser: async () => {
    const response = await api.get('/api/auth/me');
    return response.data;
  },
};

// Workspace API
export const workspaceAPI = {
  list: async () => {
    const response = await api.get('/api/workspaces');
    return response.data;
  },
  
  create: async (data: { name: string; description?: string; color?: string }) => {
    const response = await api.post('/api/workspaces', data);
    return response.data;
  },
  
  // Add more methods...
};
```

**Create `src/store/authStore.ts`**:
```typescript
import { create } from 'zustand';
import { persist } from 'zustand/middleware';

interface User {
  id: string;
  username: string;
  created_at: string;
  is_active: boolean;
}

interface AuthState {
  user: User | null;
  token: string | null;
  isAuthenticated: boolean;
  login: (token: string, user: User) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      user: null,
      token: null,
      isAuthenticated: false,
      
      login: (token, user) => {
        localStorage.setItem('token', token);
        set({ token, user, isAuthenticated: true });
      },
      
      logout: () => {
        localStorage.removeItem('token');
        set({ token: null, user: null, isAuthenticated: false });
      },
    }),
    {
      name: 'auth-storage',
    }
  )
);
```

Continue with Login/Register pages and protected routes...

---

## 🎯 Next Steps

1. **Start with Phase 1** - Backend foundation is most critical
2. **Set up CI/CD** early for automated testing
3. **Document as you go** - Update API docs with each endpoint
4. **Regular testing** - Test each phase before moving to next
5. **Incremental deployment** - Deploy backend first, then frontend

---

## 📚 Resources

- **FastAPI**: https://fastapi.tiangolo.com/
- **React**: https://react.dev/
- **shadcn/ui**: https://ui.shadcn.com/
- **Tailwind CSS**: https://tailwindcss.com/
- **React Query**: https://tanstack.com/query/latest
- **Zustand**: https://zustand-demo.pmnd.rs/

---

**Ready to start?** Begin with Phase 1, Day 1 above! 🚀
