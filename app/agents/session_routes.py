"""Local browser session creation, validation and revocation."""
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.agents.auth import authenticate
from app.agents.sessions import COOKIE_NAME, SESSION_SECONDS, create_session, revoke_session
from app.config import get_settings
from app.security import limiter

router = APIRouter(prefix='/auth', tags=['authentication'])
Owner = Annotated[str, Depends(authenticate)]


def limit_login(request: Request) -> None:
    limiter.check('login:' + (request.client.host if request.client else 'unknown'), 30)


@router.post('/login', dependencies=[Depends(limit_login)])
async def login(owner: Owner, request: Request, response: Response) -> dict:
    revoke_session(request.cookies.get(COOKIE_NAME))
    response.set_cookie(COOKIE_NAME, create_session(owner), max_age=SESSION_SECONDS, httponly=True,
                        secure=get_settings().session_cookie_secure, samesite='strict', path='/')
    return {'authenticated': True}


@router.get('/session')
async def session(owner: Owner) -> dict:
    return {'authenticated': True}


@router.post('/logout', status_code=204)
async def logout(request: Request, response: Response) -> Response:
    revoke_session(request.cookies.get(COOKIE_NAME))
    response.delete_cookie(COOKIE_NAME, path='/', secure=get_settings().session_cookie_secure, httponly=True, samesite='strict')
    response.status_code = 204
    return response
