"""서비스 계층: 회원 가입, 로그인, 토큰 확인입니다. 비밀번호는 scrypt 해시로만 저장합니다."""

import hashlib
import secrets
from typing import Any

from app.db import user_store

MANAGER_LOGIN_ID = "manager"


def hash_password(password: str, salt: bytes) -> str:
    """비밀번호를 salt 와 섞어 "salt$해시" 형식의 글자로 만듭니다."""
    return f"{salt.hex()}${hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()}"


def verify_password(password: str, saved: str) -> bool:
    """입력한 비밀번호를 같은 salt 로 해시해 저장된 값과 비교합니다."""
    if saved.startswith("scrypt$"):
        algorithm, n, r, p, salt_hex, digest = saved.split("$")
        if (algorithm, n, r, p) != ("scrypt", "16384", "8", "1"):
            return False
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=16384, r=8, p=1, dklen=32)
        return secrets.compare_digest(actual.hex(), digest)
    salt = bytes.fromhex(saved.split("$")[0])
    return secrets.compare_digest(hash_password(password, salt), saved)


def signup(login_id: str, password: str, nickname: str, role: str = "fan") -> dict[str, str] | None:
    """회원을 만듭니다. 가입 요청은 항상 팬입니다. 같은 아이디가 있으면 None 입니다."""
    added = user_store.add_user(login_id, hash_password(password, secrets.token_bytes(16)), nickname, role)
    return {"nickname": nickname, "role": role} if added else None


def ensure_manager(password: str) -> None:
    """설정된 비밀번호와 매니저 계정을 동기화합니다."""
    user = user_store.find_by_login_id(MANAGER_LOGIN_ID)
    if user is None:
        signup(MANAGER_LOGIN_ID, password, "매니저", role="manager")
    elif user["role"] != "manager":
        raise RuntimeError("manager 아이디가 일반 회원으로 존재합니다.")
    elif not verify_password(password, user["password_hash"]):
        user_store.update_password_and_clear_sessions(
            user["user_number"], hash_password(password, secrets.token_bytes(16))
        )


def login(login_id: str, password: str) -> str | None:
    """아이디와 비밀번호가 맞으면 토큰을 만들어 저장하고 돌려줍니다. 틀리면 None 입니다."""
    user = user_store.find_by_login_id(login_id)
    if user is None or not verify_password(password, user["password_hash"]):
        return None
    token = secrets.token_urlsafe(32)  # 남이 짐작할 수 없는 무작위 글자
    user_store.add_session(token, user["user_number"])
    return token


def find_user(token: str) -> dict[str, Any] | None:
    """토큰의 주인을 돌려줍니다. 발급한 지 1시간이 지난 토큰은 None 입니다."""
    return user_store.find_by_token(token)
