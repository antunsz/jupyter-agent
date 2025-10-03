# 🔧 Troubleshooting Guide

## Fixed Issues

### ✅ Issue 1: Mistune Version Incompatibility
**Error**: `'MathBlockParser' object has no attribute 'parse_axt_heading'`

**Fix**: Pinned mistune to version 3.0.2 in `backend/requirements.txt`
```python
mistune==3.0.2
```

### ✅ Issue 2: LiteLLM Tool Calls Attribute Error  
**Error**: `'Message' object has no attribute 'tool_calls'`

**Fix**: Added safe attribute checking in `backend/app/utils.py`:
```python
# Safely get tool_calls - handle both dict and object responses
if hasattr(message, 'tool_calls'):
    tool_calls = message.tool_calls or []
elif isinstance(message, dict) and 'tool_calls' in message:
    tool_calls = message['tool_calls'] or []
else:
    tool_calls = []
```

---

## Common Issues & Solutions

### 1. Notebook HTML Not Displaying

**Symptoms**: Blank screen after AI execution

**Solutions**:
- ✅ Check browser console for errors
- ✅ Verify `notebook_html` is in the API response
- ✅ Ensure `NotebookRenderer` component receives HTML
- ✅ Check that HTML is valid (not empty string)

**Debug Steps**:
```bash
# Check backend logs
docker-compose -f docker-compose.refactor.yml logs backend --tail=50

# Check frontend network tab
# Look for /api/ai/execute response
# Verify notebook_html field exists
```

---

### 2. Credential Not Found

**Symptoms**: "Credential not found" error

**Solutions**:
- ✅ Add at least one credential via "⚙️ Manage Credentials"
- ✅ Ensure credential is for the selected provider
- ✅ Check credential is not deleted
- ✅ Verify credential belongs to current user

---

### 3. AI Execution Timeout

**Symptoms**: Request takes too long, returns 500

**Solutions**:
- ✅ Check API key is valid
- ✅ Verify provider endpoint is reachable
- ✅ Increase timeout in `backend/app/config.py`
- ✅ Check rate limits on AI provider

**Debug API Key**:
```bash
# Test OpenAI key
curl https://api.openai.com/v1/models \
  -H "Authorization: Bearer YOUR_API_KEY"
```

---

### 4. Database Connection Errors

**Symptoms**: `Connection refused` to PostgreSQL

**Solutions**:
```bash
# Check PostgreSQL is running
docker-compose -f docker-compose.refactor.yml ps postgres

# Restart PostgreSQL
docker-compose -f docker-compose.refactor.yml restart postgres

# Check logs
docker-compose -f docker-compose.refactor.yml logs postgres
```

---

### 5. Frontend Build Errors

**Symptoms**: TypeScript errors, build failures

**Solutions**:
```bash
# Clear node_modules and rebuild
docker-compose -f docker-compose.refactor.yml down
docker-compose -f docker-compose.refactor.yml up -d --build frontend
```

---

## Debugging Commands

### View All Logs
```bash
docker-compose -f docker-compose.refactor.yml logs -f
```

### View Specific Service Logs
```bash
# Backend
docker-compose -f docker-compose.refactor.yml logs backend --tail=100 -f

# Frontend  
docker-compose -f docker-compose.refactor.yml logs frontend --tail=100 -f

# Database
docker-compose -f docker-compose.refactor.yml logs postgres --tail=100 -f
```

### Check Service Status
```bash
docker-compose -f docker-compose.refactor.yml ps
```

### Restart All Services
```bash
docker-compose -f docker-compose.refactor.yml restart
```

### Full Rebuild
```bash
docker-compose -f docker-compose.refactor.yml down
docker-compose -f docker-compose.refactor.yml up -d --build
```

### Access Backend Container
```bash
docker-compose -f docker-compose.refactor.yml exec backend bash

# Inside container, check Python packages
pip list

# Test database connection
python -c "from app.database import engine; print(engine.connect())"
```

---

## API Testing

### Test Authentication
```bash
# Register
curl -X POST http://localhost:8000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username": "testuser", "password": "test123"}'

# Login
curl -X POST http://localhost:8000/api/auth/login \
  -F "username=testuser" \
  -F "password=test123"

# Get current user (with token)
curl http://localhost:8000/api/auth/me \
  -H "Authorization: Bearer YOUR_TOKEN"
```

### Test AI Execution
```bash
# Execute AI agent
curl -X POST http://localhost:8000/api/ai/execute \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{
    "user_input": "Create a simple bar chart",
    "provider": "openai",
    "model": "gpt-4o-mini",
    "credential_id": "YOUR_CREDENTIAL_ID"
  }'
```

---

## Environment Variables

### Backend (.env)
```bash
# Database
DATABASE_URL=postgresql://postgres:postgres@postgres:5432/jupyter_agent

# Security
SECRET_KEY=your-secret-key-here
ACCESS_TOKEN_EXPIRE_MINUTES=43200

# AI Providers (optional, can use credentials instead)
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...
GOOGLE_API_KEY=AIza...
```

### Frontend (.env)
```bash
VITE_API_URL=http://localhost:8000
```

---

## Known Limitations

1. **Streaming**: Currently not implemented (returns full response after completion)
2. **File Upload**: Files are listed but not actually uploaded to sandbox yet
3. **Session Persistence**: Sandboxes are session-specific, not persisted
4. **WebSocket**: WebSocket endpoint exists but not used in frontend yet

---

## Performance Tips

### 1. Reduce Token Usage
- Use smaller models (gpt-4o-mini instead of gpt-4o)
- Keep prompts concise
- Limit output tokens

### 2. Speed Up Execution
- Use local models (Ollama) for development
- Cache credentials
- Pre-warm sandboxes

### 3. Database Optimization
```bash
# Inside postgres container
docker-compose -f docker-compose.refactor.yml exec postgres psql -U postgres -d jupyter_agent

# Create indexes
CREATE INDEX idx_notebooks_workspace ON notebooks(workspace_id);
CREATE INDEX idx_credentials_user ON user_credentials(user_id);
```

---

## Getting Help

### Check These First
1. ✅ All services running: `docker-compose ps`
2. ✅ No port conflicts: `lsof -i :3000 -i :8000 -i :5432`
3. ✅ Valid credentials added
4. ✅ API keys are correct
5. ✅ Browser console has no errors

### Useful Debug Info
When reporting issues, include:
- Backend logs (last 50 lines)
- Frontend console output
- Browser network tab (failed requests)
- Service status output
- Steps to reproduce

---

## Success Checklist

After fixing issues, test:
- [ ] Can register/login
- [ ] Can create workspace
- [ ] Can create notebook
- [ ] Can add credential
- [ ] Can select provider/model
- [ ] Can execute AI agent
- [ ] Notebook HTML renders correctly
- [ ] Code execution shows output
- [ ] Images/plots display
- [ ] Error messages are clear

---

**All issues should now be resolved! Try executing an AI agent in your notebook.** 🚀
