# from fastapi import FastAPI
# from fastapi.middleware.cors import CORSMiddleware
# from app.core.config import settings
# from app.routes import auth, users, leads
# from app.routes import auth, leads, users
# app.include_router(auth.router)
# app.include_router(leads.router)
# app.include_router(users.router)

# app = FastAPI(title="TeamDash")

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=settings.CORS_ORIGINS,
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# app.include_router(auth.router)
# app.include_router(users.router)
# app.include_router(leads.router)

# @app.get("/health")
# async def health():
#     return {"ok": True}
# from fastapi import FastAPI
# from fastapi.middleware.cors import CORSMiddleware
# from app.core.config import settings
# from app.routes import auth, users, leads
# from app.routes import outreach  # NEW

# app = FastAPI(title="TeamDash")

# # Middleware for CORS
# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=settings.CORS_ORIGINS,
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# # Routers
# app.include_router(auth.router)
# app.include_router(users.router)
# app.include_router(leads.router)
# app.include_router(outreach.router)  # after auth/users/leads

# # Health check
# @app.get("/health")
# async def health():
#     return {"ok": True}
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.routes import auth, users, leads
from app.routes.outreach import router as outreach_router
from app.routes import outreach
from app.routes import templates  # NEW
from app.routes import track
from app.routes import analytics  # NEW


app = FastAPI(title="TeamDash")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(leads.router)
app.include_router(outreach_router)
app.include_router(outreach.router)
app.include_router(templates.router)
app.include_router(track.router)  # NEW
app.include_router(analytics.router) # NEW

@app.get("/health")
async def health():
    return {"ok": True}