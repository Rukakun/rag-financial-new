"""登录、刷新、退出与本人账号路由。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.repositories.accounts import Account, Role
from app.security.session_service import LIFETIME, Identity, InvalidCredentials, verify_password
from .contracts import ApiError, Identifier, Input, NewPassword, Password, error_responses, string_header

router = APIRouter(prefix="/auth")
bearer = HTTPBearer(bearerFormat="JWT", auto_error=False)
COOKIE = "rag_demo_refresh"
COOKIE_PATH = "/api/v1/auth"
refresh_cookie = APIKeyCookie(name=COOKIE, scheme_name="RefreshCookie", auto_error=False)

SET_REFRESH_COOKIE = string_header(f"设置、轮换或清除 HttpOnly Cookie {COOKIE}。")
TOKEN_HEADERS = {"Set-Cookie": SET_REFRESH_COOKIE, "Cache-Control": string_header("no-store")}


def origin_parameter(*, required: bool) -> dict:
    """声明由同源校验读取的请求头，保留当前 403 行为。"""
    return {"parameters": [{"name": "Origin", "in": "header", "required": required,
                            "description": "如有提供，必须与部署配置的源一致。", "schema": {"type": "string"}}]}


class Login(Input):
    username: Identifier
    password: Password


class ChangePassword(Input):
    old_password: Password
    new_password: NewPassword


class UserSummary(BaseModel):
    id: str
    username: str
    role: Role
    enabled: bool
    group_ids: list[str]


class LoginResult(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummary


def summary(user: Account) -> UserSummary:
    """仅展示用户资料，排除凭据字段。"""
    return UserSummary.model_validate(user, from_attributes=True)


def current_identity(request: Request, credentials: Annotated[
    HTTPAuthorizationCredentials | None, Depends(bearer)
]) -> Identity:
    """从请求验证实时身份和会话。"""
    if not credentials:
        raise InvalidCredentials
    identity = request.app.state.sessions.authenticate(credentials.credentials)
    request.state.actor_id = identity.user.id
    return identity


def current_admin(identity: Annotated[Identity, Depends(current_identity)]) -> Identity:
    """仅允许当前启用的系统管理员执行系统操作。"""
    if identity.user.role != "system_admin":
        raise ApiError(403, "FORBIDDEN", "需要系统管理员权限。")
    return identity


Current = Annotated[Identity, Depends(current_identity)]
Admin = Annotated[Identity, Depends(current_admin)]


def require_origin(request: Request) -> None:
    """携带浏览器 Cookie 的入口要求显式匹配配置的源。"""
    if request.headers.get("origin") != request.app.state.origin:
        raise ApiError(403, "FORBIDDEN", "请求来源不受信任。")


def login_result(request: Request, response: Response, identity: Identity, refresh: str) -> LoginResult:
    """写入 HttpOnly 刷新 Cookie 并返回访问凭据。"""
    request.state.actor_id = identity.user.id
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        COOKIE, refresh, max_age=int(LIFETIME.total_seconds()), path=COOKIE_PATH,
        httponly=True, secure=request.app.state.origin.startswith("https://"), samesite="strict",
    )
    token = request.app.state.sessions.access_token(identity.user, identity.session_id)
    return LoginResult(access_token=token, user=summary(identity.user))


@router.post("/login", responses={**error_responses(401, 403), 200: {"headers": TOKEN_HEADERS}},
             openapi_extra=origin_parameter(required=False))
def login(payload: Login, request: Request, response: Response) -> LoginResult:
    if "origin" in request.headers:
        require_origin(request)
    identity, refresh = request.app.state.sessions.login(payload.username, payload.password)
    return login_result(request, response, identity, refresh)


@router.post("/refresh", responses={**error_responses(403), 200: {"headers": TOKEN_HEADERS}},
             openapi_extra=origin_parameter(required=True))
def refresh(request: Request, response: Response, token: Annotated[str | None, Depends(refresh_cookie)]) -> LoginResult:
    require_origin(request)
    if not token:
        raise InvalidCredentials
    identity, next_token = request.app.state.sessions.refresh(token)
    return login_result(request, response, identity, next_token)


@router.post("/logout", status_code=204, responses={
    **error_responses(403), 204: {"headers": {"Set-Cookie": SET_REFRESH_COOKIE}},
}, openapi_extra=origin_parameter(required=True))
def logout(request: Request, response: Response, identity: Current) -> None:
    require_origin(request)
    request.app.state.sessions.logout(identity)
    response.delete_cookie(COOKIE, path=COOKIE_PATH, httponly=True, samesite="strict",
                           secure=request.app.state.origin.startswith("https://"))


@router.get("/me")
def me(identity: Current) -> UserSummary:
    return summary(identity.user)


@router.put("/password", status_code=204, responses=error_responses(409))
def change_password(payload: ChangePassword, request: Request, identity: Current) -> None:
    if not verify_password(identity.user.password_hash, payload.old_password):
        raise InvalidCredentials
    if not request.app.state.sessions.update_password(identity.user, payload.new_password):
        raise ApiError(409, "INVALID_STATE", "账号状态已变更，请重新登录。")
