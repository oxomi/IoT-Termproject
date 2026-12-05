# 언제비어? 웹앱 이미지 (OpenShift에서 Docker 전략 BuildConfig로 빌드)
# - Red Hat UBI 기반 Python 3.12, non-root(UID 1001) 실행
# - OpenShift는 임의 UID + GID 0으로 실행하므로 파일 그룹을 0으로 둔다
FROM registry.access.redhat.com/ubi9/python-312:latest

WORKDIR /opt/app-root/src

COPY --chown=1001:0 requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=1001:0 alembic.ini .
COPY --chown=1001:0 migrations ./migrations
COPY --chown=1001:0 app ./app

USER 1001
ENV PYTHONUNBUFFERED=1
EXPOSE 8080

# Route(TLS 종료) 뒤에서 실행: 프록시 헤더 신뢰
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-access-log"]
