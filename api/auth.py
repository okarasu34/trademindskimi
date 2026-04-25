from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()

class LoginRequest(BaseModel):
    email: str
    password: str

async def get_current_user():
    from db.models import User
    return User(id="mock-user-id", email="demo@trademinds.ai", full_name="Demo User")

@router.post("/login")
async def login(body: LoginRequest):
    return {"access_token": "demo-token", "token_type": "bearer"}

@router.get("/me")
async def me(user = Depends(get_current_user)):
    return {"id": str(user.id), "email": user.email}
