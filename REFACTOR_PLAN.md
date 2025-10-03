# 🔄 Refactor Plan: Gradio → React + FastAPI

## Executive Summary

Refactor the Jupyter Agent application from a monolithic Gradio-based architecture to a modern, scalable **React frontend** + **FastAPI backend** architecture.

### Why Refactor?

**Current Pain Points with Gradio:**
- ❌ **Mixed Concerns**: UI and business logic tightly coupled in 4000-line `app.py`
- ❌ **Limited UI Control**: Difficult to create modern, dynamic interfaces
- ❌ **State Management**: Complex component state handling
- ❌ **Poor Developer Experience**: Hard to test, debug, and maintain
- ❌ **Scaling Issues**: Not suitable for production-grade applications
- ❌ **Limited Customization**: Constrained by Gradio's component system

**Benefits of React + FastAPI:**
- ✅ **Separation of Concerns**: Clean API layer + independent frontend
- ✅ **Modern UI/UX**: Full control with React + Tailwind + shadcn/ui
- ✅ **Better Performance**: Optimized API calls, lazy loading, code splitting
- ✅ **Type Safety**: TypeScript frontend + Pydantic backend
- ✅ **Scalability**: Horizontal scaling, CDN support, microservices-ready
- ✅ **Developer Experience**: Hot reload, better debugging, testable code
- ✅ **Real-time Features**: WebSocket support for live updates

---

## 📋 Current Architecture Analysis

### Technology Stack (Current)
- **Frontend**: Gradio (Python UI framework)
- **Backend**: Mixed with frontend (3983 lines in `app.py`)
- **Database**: PostgreSQL + SQLAlchemy
- **AI Integration**: LiteLLM (OpenAI, Anthropic, Google, Cohere, Ollama, Azure, HuggingFace)
- **Code Execution**: Jupyter Kernel (ipykernel)
- **Containerization**: Docker + Docker Compose

### Key Modules (Reusable)
```
✅ models.py              - SQLAlchemy models (100% reusable)
✅ database.py            - Database manager (100% reusable)
✅ user_manager.py        - Business logic (100% reusable)
✅ config.py              - AI provider config (100% reusable)
✅ jupyter_handler.py     - Notebook execution (100% reusable)
✅ utils.py               - Helper functions (100% reusable)
✅ i18n.py                - Internationalization (adapt for frontend)
✅ local_jupyter.py       - Jupyter sandbox (100% reusable)
❌ app.py                 - Replace entirely with FastAPI routes
```

### Features Inventory
1. **Authentication & Authorization**
   - User registration/login
   - Session management (token-based)
   - Password hashing (SHA-256)

2. **Workspace Management**
   - CRUD operations for workspaces
   - Color themes
   - Ownership and permissions

3. **Notebook Management**
   - Create, read, update, delete notebooks
   - File path management
   - Last accessed tracking

4. **AI Agent Execution**
   - Multi-provider support (7 providers)
   - Streaming responses
   - Tool calling (code execution)
   - Context management

5. **Credential Management**
   - Store API keys per user
   - Multiple credentials per provider
   - Default credential selection

6. **Internationalization**
   - English, Spanish, Portuguese
   - Dynamic language switching

---

## 🏗️ Proposed Architecture

### System Overview
```
┌─────────────────────────────────────────────────────────────┐
│                        CLIENT LAYER                          │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  React App (TypeScript + Vite)                       │   │
│  │  - Tailwind CSS + shadcn/ui                          │   │
│  │  - React Query (data fetching)                       │   │
│  │  - Zustand (state management)                        │   │
│  │  - React Router (navigation)                         │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
                            ↕ HTTPS + WebSocket
┌─────────────────────────────────────────────────────────────┐
│                      API GATEWAY LAYER                       │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  FastAPI Application (Python 3.10+)                  │   │
│  │  - REST API endpoints                                │   │
│  │  - WebSocket endpoints                               │   │
│  │  - JWT authentication                                │   │
│  │  - CORS middleware                                   │   │
│  │  - Rate limiting                                     │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
                            ↕ SQLAlchemy ORM
┌─────────────────────────────────────────────────────────────┐
│                     BUSINESS LOGIC LAYER                     │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  Existing Python Modules (Reused)                    │   │
│  │  - user_manager.py                                   │   │
│  │  - config.py                                         │   │
│  │  - jupyter_handler.py                                │   │
│  │  - utils.py                                          │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
                            ↕ PostgreSQL Protocol
┌─────────────────────────────────────────────────────────────┐
│                        DATA LAYER                            │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  PostgreSQL Database                                 │   │
│  │  - users, sessions, workspaces                       │   │
│  │  - notebooks, user_credentials                       │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

---

## 📁 New Project Structure

```
jupyter-agent-2/
├── backend/                          # FastAPI Backend
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                   # FastAPI app entry point
│   │   ├── config.py                 # App configuration (from existing)
│   │   ├── dependencies.py           # Dependency injection
│   │   │
│   │   ├── api/                      # API Routes
│   │   │   ├── __init__.py
│   │   │   ├── auth.py               # Authentication endpoints
│   │   │   ├── workspaces.py         # Workspace CRUD
│   │   │   ├── notebooks.py          # Notebook CRUD
│   │   │   ├── credentials.py        # Credential management
│   │   │   ├── ai_agent.py           # AI execution endpoints
│   │   │   └── websocket.py          # WebSocket handlers
│   │   │
│   │   ├── models/                   # Pydantic schemas + SQLAlchemy models
│   │   │   ├── __init__.py
│   │   │   ├── db_models.py          # SQLAlchemy (from existing models.py)
│   │   │   ├── schemas.py            # Pydantic request/response models
│   │   │   └── enums.py              # Shared enums
│   │   │
│   │   ├── core/                     # Core business logic
│   │   │   ├── __init__.py
│   │   │   ├── database.py           # DB connection (from existing)
│   │   │   ├── user_manager.py       # User logic (from existing)
│   │   │   ├── jupyter_handler.py    # Notebook execution (from existing)
│   │   │   ├── ai_config.py          # AI providers (from config.py)
│   │   │   └── sandbox.py            # Jupyter sandbox (from local_jupyter.py)
│   │   │
│   │   ├── services/                 # Service layer
│   │   │   ├── __init__.py
│   │   │   ├── auth_service.py       # Authentication logic
│   │   │   ├── workspace_service.py  # Workspace operations
│   │   │   ├── notebook_service.py   # Notebook operations
│   │   │   └── ai_service.py         # AI execution service
│   │   │
│   │   └── utils/                    # Utilities
│   │       ├── __init__.py
│   │       ├── security.py           # JWT, password hashing
│   │       ├── validators.py         # Input validation
│   │       └── helpers.py            # Common helpers
│   │
│   ├── tests/                        # Backend tests
│   │   ├── test_auth.py
│   │   ├── test_workspaces.py
│   │   └── test_notebooks.py
│   │
│   ├── alembic/                      # Database migrations
│   │   └── versions/
│   │
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .env.example
│
├── frontend/                         # React Frontend
│   ├── src/
│   │   ├── main.tsx                  # App entry point
│   │   ├── App.tsx                   # Root component
│   │   │
│   │   ├── pages/                    # Route pages
│   │   │   ├── Login.tsx
│   │   │   ├── Register.tsx
│   │   │   ├── Dashboard.tsx
│   │   │   ├── WorkspaceDetail.tsx
│   │   │   └── NotebookView.tsx
│   │   │
│   │   ├── components/               # React components
│   │   │   ├── ui/                   # shadcn/ui components
│   │   │   ├── layout/
│   │   │   │   ├── Header.tsx
│   │   │   │   ├── Sidebar.tsx
│   │   │   │   └── Layout.tsx
│   │   │   ├── auth/
│   │   │   │   ├── LoginForm.tsx
│   │   │   │   └── RegisterForm.tsx
│   │   │   ├── workspace/
│   │   │   │   ├── WorkspaceCard.tsx
│   │   │   │   ├── WorkspaceList.tsx
│   │   │   │   └── CreateWorkspaceModal.tsx
│   │   │   ├── notebook/
│   │   │   │   ├── NotebookCard.tsx
│   │   │   │   ├── NotebookList.tsx
│   │   │   │   └── CreateNotebookModal.tsx
│   │   │   └── ai-agent/
│   │   │       ├── ChatInterface.tsx
│   │   │       ├── CodeCell.tsx
│   │   │       └── NotebookRenderer.tsx
│   │   │
│   │   ├── hooks/                    # Custom React hooks
│   │   │   ├── useAuth.ts
│   │   │   ├── useWorkspaces.ts
│   │   │   ├── useNotebooks.ts
│   │   │   └── useWebSocket.ts
│   │   │
│   │   ├── lib/                      # Library code
│   │   │   ├── api.ts                # API client (axios)
│   │   │   ├── websocket.ts          # WebSocket client
│   │   │   └── utils.ts              # Utility functions
│   │   │
│   │   ├── store/                    # State management
│   │   │   ├── authStore.ts          # Auth state (Zustand)
│   │   │   ├── workspaceStore.ts
│   │   │   └── notebookStore.ts
│   │   │
│   │   ├── types/                    # TypeScript types
│   │   │   ├── auth.ts
│   │   │   ├── workspace.ts
│   │   │   ├── notebook.ts
│   │   │   └── api.ts
│   │   │
│   │   └── styles/
│   │       └── globals.css
│   │
│   ├── public/
│   ├── index.html
│   ├── package.json
│   ├── vite.config.ts
│   ├── tailwind.config.js
│   ├── tsconfig.json
│   └── Dockerfile
│
├── db/                               # Database (existing)
│   └── init/
│       ├── 01_init_schema.sql
│       └── 02_development_data.sql
│
├── docker-compose.yml                # Updated orchestration
├── docker-compose.dev.yml            # Development setup
├── .gitignore
├── README.md                         # Updated documentation
└── REFACTOR_PLAN.md                  # This file
```

---

## 🔧 Technology Stack (New)

### Backend (FastAPI)
- **Framework**: FastAPI 0.109+
- **ASGI Server**: Uvicorn
- **Database**: PostgreSQL 15 + SQLAlchemy 2.0
- **Authentication**: JWT (python-jose)
- **Validation**: Pydantic v2
- **Testing**: pytest + pytest-asyncio
- **AI Integration**: LiteLLM (existing)
- **Code Execution**: Jupyter (existing)

### Frontend (React)
- **Framework**: React 18 + TypeScript
- **Build Tool**: Vite
- **Styling**: Tailwind CSS 3
- **Component Library**: shadcn/ui (Radix UI)
- **State Management**: Zustand + React Query
- **Routing**: React Router v6
- **API Client**: Axios
- **WebSocket**: native WebSocket API
- **Icons**: Lucide React
- **Forms**: React Hook Form + Zod validation

### DevOps
- **Containerization**: Docker + Docker Compose
- **Reverse Proxy**: Nginx (production)
- **CI/CD**: GitHub Actions (future)
- **Monitoring**: (future)

---

## 📝 Implementation Phases

### Phase 1: Backend Foundation (Week 1)
**Goal**: Create FastAPI backend with core authentication

**Tasks**:
1. ✅ Setup FastAPI project structure
2. ✅ Port database models from `models.py` → `app/models/db_models.py`
3. ✅ Create Pydantic schemas in `app/models/schemas.py`
4. ✅ Implement JWT authentication (`app/api/auth.py`)
5. ✅ Setup database connection & migrations
6. ✅ Create basic health check endpoint
7. ✅ Test authentication flow

**Deliverables**:
- Working `/api/auth/login` and `/api/auth/register` endpoints
- JWT token generation and validation
- User session management

### Phase 2: Core API Endpoints (Week 2)
**Goal**: Implement workspace and notebook CRUD operations

**Tasks**:
1. ✅ Workspace endpoints (`/api/workspaces`)
   - GET `/api/workspaces` - List user workspaces
   - POST `/api/workspaces` - Create workspace
   - GET `/api/workspaces/{id}` - Get workspace details
   - PATCH `/api/workspaces/{id}` - Update workspace
   - DELETE `/api/workspaces/{id}` - Delete workspace

2. ✅ Notebook endpoints (`/api/notebooks`)
   - GET `/api/workspaces/{id}/notebooks` - List notebooks
   - POST `/api/workspaces/{id}/notebooks` - Create notebook
   - GET `/api/notebooks/{id}` - Get notebook
   - DELETE `/api/notebooks/{id}` - Delete notebook

3. ✅ Credential endpoints (`/api/credentials`)
   - GET `/api/credentials` - List user credentials
   - POST `/api/credentials` - Add credential
   - DELETE `/api/credentials/{id}` - Delete credential

**Deliverables**:
- Fully functional REST API for workspaces, notebooks, credentials
- Comprehensive API documentation (OpenAPI/Swagger)

### Phase 3: AI Agent Integration (Week 3)
**Goal**: Implement AI execution with streaming support

**Tasks**:
1. ✅ Port `jupyter_handler.py` and `utils.py` to services
2. ✅ Create AI execution endpoint with streaming
3. ✅ Implement WebSocket for real-time notebook updates
4. ✅ Setup sandbox management per session
5. ✅ Integrate LiteLLM with all providers

**Deliverables**:
- POST `/api/ai/execute` - Execute AI agent
- WebSocket `/ws/notebook/{session_id}` - Real-time updates
- Streaming notebook execution

### Phase 4: Frontend Foundation (Week 4)
**Goal**: Create React app with authentication

**Tasks**:
1. ✅ Initialize Vite + React + TypeScript project
2. ✅ Setup Tailwind CSS + shadcn/ui
3. ✅ Create routing structure (React Router)
4. ✅ Implement authentication pages
   - Login page
   - Register page
   - Protected route wrapper
5. ✅ Setup API client with Axios
6. ✅ Implement auth state management (Zustand)
7. ✅ Create layout components (Header, Sidebar)

**Deliverables**:
- Working login/register flow
- Protected routes
- Basic layout structure

### Phase 5: Dashboard & Workspaces (Week 5)
**Goal**: Build workspace management UI

**Tasks**:
1. ✅ Create Dashboard page
2. ✅ Build WorkspaceCard component
3. ✅ Build WorkspaceList with grid layout
4. ✅ Create CreateWorkspaceModal
5. ✅ Implement workspace color picker
6. ✅ Add workspace actions (edit, delete)
7. ✅ Setup React Query for data fetching

**Deliverables**:
- Functional dashboard with workspace management
- Create, read, update, delete workspaces

### Phase 6: Notebook Management (Week 6)
**Goal**: Build notebook UI and viewer

**Tasks**:
1. ✅ Create WorkspaceDetail page
2. ✅ Build NotebookCard component
3. ✅ Build NotebookList component
4. ✅ Create CreateNotebookModal
5. ✅ Implement notebook actions
6. ✅ Create NotebookView page

**Deliverables**:
- Functional notebook management UI
- Notebook list and detail views

### Phase 7: AI Agent UI (Week 7)
**Goal**: Build interactive AI chat and code execution UI

**Tasks**:
1. ✅ Create ChatInterface component
2. ✅ Build message rendering (markdown support)
3. ✅ Create CodeCell component with syntax highlighting
4. ✅ Implement WebSocket connection
5. ✅ Add streaming message support
6. ✅ Build NotebookRenderer for results
7. ✅ Add credential selector in UI

**Deliverables**:
- Working AI chat interface
- Real-time code execution with visual feedback
- Notebook-style output rendering

### Phase 8: Internationalization & Polish (Week 8)
**Goal**: Add i18n and polish the UI

**Tasks**:
1. ✅ Setup i18next for React
2. ✅ Port translations from `i18n.py`
3. ✅ Add language selector
4. ✅ Implement responsive design improvements
5. ✅ Add loading states and error handling
6. ✅ Implement toast notifications
7. ✅ Add keyboard shortcuts
8. ✅ Accessibility improvements

**Deliverables**:
- Multi-language support
- Polished, responsive UI
- Excellent UX with proper feedback

### Phase 9: Docker & Deployment (Week 9)
**Goal**: Containerize and prepare for production

**Tasks**:
1. ✅ Create backend Dockerfile
2. ✅ Create frontend Dockerfile (multi-stage build)
3. ✅ Update docker-compose.yml for 3-tier architecture
4. ✅ Add Nginx reverse proxy configuration
5. ✅ Setup environment variable management
6. ✅ Create production docker-compose
7. ✅ Write deployment documentation

**Deliverables**:
- Production-ready Docker setup
- Complete deployment guide

### Phase 10: Testing & Documentation (Week 10)
**Goal**: Comprehensive testing and documentation

**Tasks**:
1. ✅ Backend unit tests (pytest)
2. ✅ Backend integration tests
3. ✅ Frontend component tests (Vitest + React Testing Library)
4. ✅ E2E tests (Playwright - optional)
5. ✅ API documentation (OpenAPI)
6. ✅ Update README
7. ✅ Create migration guide from Gradio

**Deliverables**:
- 80%+ test coverage
- Comprehensive documentation
- Migration guide

---

## 🔄 Migration Strategy

### Data Migration
**No database changes needed!** ✅
- PostgreSQL schema remains identical
- Existing user data, workspaces, notebooks all compatible
- Only application layer changes

### Gradual Rollout
1. **Development Phase**: Build new stack in parallel
2. **Testing Phase**: Test with subset of users
3. **Production Cutover**: Switch to new stack
4. **Rollback Plan**: Keep Gradio version available for 2 weeks

---

## 📊 API Endpoint Specification

### Authentication
```
POST   /api/auth/register       - Register new user
POST   /api/auth/login          - Login user
POST   /api/auth/logout         - Logout user
GET    /api/auth/me             - Get current user info
POST   /api/auth/refresh        - Refresh JWT token
```

### Workspaces
```
GET    /api/workspaces                    - List user workspaces
POST   /api/workspaces                    - Create workspace
GET    /api/workspaces/{workspace_id}     - Get workspace details
PATCH  /api/workspaces/{workspace_id}     - Update workspace
DELETE /api/workspaces/{workspace_id}     - Delete workspace
```

### Notebooks
```
GET    /api/workspaces/{workspace_id}/notebooks  - List notebooks in workspace
POST   /api/workspaces/{workspace_id}/notebooks  - Create notebook
GET    /api/notebooks/{notebook_id}              - Get notebook details
PATCH  /api/notebooks/{notebook_id}              - Update notebook
DELETE /api/notebooks/{notebook_id}              - Delete notebook
```

### Credentials
```
GET    /api/credentials             - List user credentials
POST   /api/credentials             - Add new credential
GET    /api/credentials/{id}        - Get credential details
PATCH  /api/credentials/{id}        - Update credential
DELETE /api/credentials/{id}        - Delete credential
```

### AI Agent
```
POST   /api/ai/execute              - Execute AI agent (streaming)
GET    /api/ai/providers            - List available AI providers
GET    /api/ai/models/{provider}    - List models for provider
WS     /ws/notebook/{session_id}    - WebSocket for real-time updates
```

---

## 🎨 UI Component Hierarchy

```
App
├── Router
│   ├── Public Routes
│   │   ├── /login → LoginPage
│   │   └── /register → RegisterPage
│   │
│   └── Protected Routes (with Layout)
│       ├── / → Dashboard
│       │   ├── Header
│       │   ├── WorkspaceGrid
│       │   │   └── WorkspaceCard[]
│       │   └── CreateWorkspaceButton
│       │
│       ├── /workspace/:id → WorkspaceDetail
│       │   ├── Header
│       │   ├── WorkspaceInfo
│       │   ├── NotebookGrid
│       │   │   └── NotebookCard[]
│       │   └── CreateNotebookButton
│       │
│       └── /notebook/:id → NotebookView
│           ├── Header
│           ├── NotebookContext
│           ├── AIAgentChat
│           │   ├── MessageList
│           │   │   ├── MessageBubble[]
│           │   │   └── CodeCell[]
│           │   ├── InputBox
│           │   └── ProviderSelector
│           └── NotebookRenderer
```

---

## 🧪 Testing Strategy

### Backend Tests
- **Unit Tests**: Individual functions, services
- **Integration Tests**: API endpoints, database operations
- **Load Tests**: Performance under concurrent users

### Frontend Tests
- **Component Tests**: UI components in isolation
- **Integration Tests**: Page flows
- **E2E Tests**: Complete user journeys

---

## 📈 Success Metrics

### Performance
- ✅ API response time < 200ms (p95)
- ✅ Page load time < 2s
- ✅ Real-time latency < 100ms

### Code Quality
- ✅ Test coverage > 80%
- ✅ Zero critical security issues
- ✅ TypeScript strict mode enabled

### User Experience
- ✅ Lighthouse score > 90
- ✅ Mobile-responsive design
- ✅ Accessibility (WCAG 2.1 AA)

---

## 🚀 Getting Started

### Prerequisites
- Docker & Docker Compose
- Node.js 18+ (for local frontend development)
- Python 3.10+ (for local backend development)

### Quick Start (Development)
```bash
# Start PostgreSQL
docker-compose up postgres -d

# Backend development
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Frontend development
cd frontend
npm install
npm run dev
```

### Production Deployment
```bash
docker-compose -f docker-compose.prod.yml up -d
```

---

## 📞 Support & Questions

For questions during implementation:
1. Review this plan document
2. Check existing code in `jupyter-agent/` folder
3. Refer to API documentation at `/docs` (FastAPI)
4. Review React component storybook (future)

---

**Status**: 📋 Planning Complete - Ready for Implementation
**Last Updated**: 2025-10-02
**Estimated Timeline**: 10 weeks
**Team Size**: 1-2 developers
