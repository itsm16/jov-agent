from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.config import cors_allow_credentials, cors_origins
from api.routes import router

app = FastAPI(title="Talent Market Scout API")

allowed_origins = cors_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=cors_allow_credentials(allowed_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/")
async def root() -> dict[str, str]:
    return {"message": "running"}
