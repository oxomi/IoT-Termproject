"""환경변수 기반 설정. 비밀값(DATABASE_URL, SESSION_SECRET, AGENT_TOKEN)은 코드에 두지 않는다."""
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str
    session_secret: str
    agent_token: str
    # 서버별 토큰(선택): "lab-server-01=tokenA,mock-server-01=tokenB". 지정된 서버는 이 토큰만 허용.
    agent_tokens: str = ""

    session_https_only: bool = False  # ROSA(HTTPS)에서는 true
    session_max_age_seconds: int = 60 * 60 * 12

    # 상태 판별 임계값 (설계서 제안값)
    stale_seconds: int = 150
    idle_required_seconds: int = 180
    sample_gap_seconds: int = 90
    busy_vram_mib: int = 256
    busy_util_pct: int = 10  # 상시 떠 있는 가벼운 프로세스(5~7%)는 사용 중으로 보지 않음
    # 프로세스가 VRAM을 잡고 있어도 사용률(5초 간격 측정의 구간 최댓값)이 이 시간 연속 busy_util_pct 이하면
    # '유휴 점유'로 보고 AVAILABLE. 빈 GPU 기준(idle_required_seconds)과 같게 둔다.
    idle_hold_seconds: int = 180
    reservation_lead_minutes: int = 10

    # 예약
    max_reservation_hours: int = 24
    immediate_fresh_seconds: int = 90
    immediate_window_seconds: int = 60  # 시작 시각이 now+60초 이내면 즉시 예약으로 본다

    # 백그라운드 재평가
    reevaluate_interval_seconds: int = 10
    reevaluate_enabled: bool = True

    ui_poll_seconds: int = 15

    # 메일 알림 (SMTP_HOST·MAIL_FROM이 비어 있으면 메일 발송 안 함). 예: Gmail → smtp.gmail.com / 587 / 앱 비밀번호
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    smtp_username: str = ""
    smtp_password: str = ""
    mail_from: str = ""
    app_base_url: str = "http://localhost:8080"  # 메일 본문의 링크
    mail_interval_seconds: int = 10
    mail_max_age_minutes: int = 30  # 이보다 오래된 미발송 알림은 보내지 않음(이미 상황이 바뀌었을 수 있음)
    mail_max_attempts: int = 3

    @property
    def mail_configured(self) -> bool:
        return bool(self.smtp_host and self.mail_from)

    def token_for_server(self, server_id: str) -> str:
        for pair in filter(None, (p.strip() for p in self.agent_tokens.split(","))):
            sid, _, tok = pair.partition("=")
            if sid.strip() == server_id and tok.strip():
                return tok.strip()
        return self.agent_token


@lru_cache
def get_settings() -> Settings:
    return Settings()
