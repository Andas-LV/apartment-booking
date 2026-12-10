from redis.asyncio import Redis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import Conflict, Unauthorized
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.models import User
from app.repositories.users import UserRepository
from app.schemas.auth import RegisterIn, TokenPair


class AuthService:
    def __init__(self, session: AsyncSession, redis: Redis, settings: Settings):
        self.session, self.redis, self.settings = session, redis, settings
        self.users = UserRepository(session)

    async def register(self, data: RegisterIn) -> User:
        user = User(
            email=data.email.lower(),
            full_name=data.full_name,
            password_hash=hash_password(data.password),
        )
        self.users.add(user)
        try:
            await self.session.commit()
        except IntegrityError as exc:  # ошибку БД переводим в доменную
            raise Conflict("Такой email уже зарегистрирован") from exc
        return user

    async def login(self, email: str, password: str) -> TokenPair:
        user = await self.users.by_email(email.lower())
        if not user or not verify_password(password, user.password_hash):
            raise Unauthorized("Неверный email или пароль")
        return await self._issue(user.id)

    async def refresh(self, token: str) -> TokenPair:
        payload = decode_token(self.settings, token, "refresh")
        # ротация: старый refresh можно использовать только один раз
        if not await self.redis.delete(f"refresh:{payload['jti']}"):
            raise Unauthorized("Refresh token отозван или уже использован")
        return await self._issue(int(payload["sub"]))

    async def logout(self, token: str) -> None:
        payload = decode_token(self.settings, token, "refresh")
        await self.redis.delete(f"refresh:{payload['jti']}")

    async def _issue(self, user_id: int) -> TokenPair:
        s = self.settings
        access, _ = create_token(s, user_id, "access", s.access_ttl_sec)
        refresh, jti = create_token(s, user_id, "refresh", s.refresh_ttl_sec)
        await self.redis.set(f"refresh:{jti}", user_id, ex=s.refresh_ttl_sec)
        return TokenPair(access_token=access, refresh_token=refresh)
