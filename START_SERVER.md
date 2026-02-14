# Starting RealtyFlow AI Backend

## Prerequisites
- Python 3.11 or 3.12 (not 3.14)
- Virtual environment activated
- All dependencies installed

## Steps

1. Activate virtual environment:
```bash
cd realty-flow-ai
source backend/.venv/bin/activate  # Mac/Linux
# OR
backend\\.venv\\Scripts\\activate  # Windows
```

2. Start the server:
```bash
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

3. Verify server health:
```bash
curl http://127.0.0.1:8000/health
# Expected: {"status":"healthy"}
```

4. Test all endpoints:
```bash
cd backend
python test_all_endpoints.py
```

5. View API docs:
- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

## Common Issues

CORS errors:
- Confirm `backend/main.py` has `allow_origins=["*"]` for development.

Import errors:
- Ensure required `__init__.py` files are present.
- Restart the server after making route/module changes.

Database errors:
- Confirm `.env` has a valid `DATABASE_URL`.
- Initialize DB tables if needed:
```bash
python init_database.py
```
