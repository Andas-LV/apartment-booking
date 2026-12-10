from fastapi import APIRouter, Depends

from app.api.deps import AuthDep, CurrentUser, rate_limit, verify_captcha
from app.schemas.auth import LoginIn, RefreshIn, RegisterIn, TokenPair, UserOut

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(rate_limit)])


@router.post(
    "/register",
    response_model=UserOut,
    status_code=201,
    dependencies=[Depends(verify_captcha)],
)
async def register(body: RegisterIn, service: AuthDep):
    return await service.register(body)


@router.post("/login", response_model=TokenPair)
async def login(body: LoginIn, service: AuthDep):
    return await service.login(body.email, body.password)


@router.post("/refresh", response_model=TokenPair)
async def refresh(body: RefreshIn, service: AuthDep):
    return await service.refresh(body.refresh_token)


@router.post("/logout", status_code=204)
async def logout(body: RefreshIn, service: AuthDep):
    await service.logout(body.refresh_token)


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser):
    return user
