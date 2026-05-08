# SHOW-GY EC2 배포 체크리스트

> 모든 컴포넌트를 EC2 인스턴스로 분리 배포하는 시나리오 기준.
> 작성일: 2026-04-11 / 대상 브랜치: `temp/0410`

---

## 0. 인스턴스 토폴로지

| # | 인스턴스 | 디렉토리 | 권장 타입 | Inbound (배포 후 최종) | 비고 |
|---|---|---|---|---|---|
| 1 | **Backend** | `show-gy-backend` | `t3.medium` | 80/443 (Nginx), 9090 (Prometheus, 본인만) | API 서버, Prometheus 호스팅 |
| 2 | **AI Server** | `show-gy-AI` | `t3.medium` (또는 GPU) | 8001 (Backend SG에서만) | LangGraph + Groq client |
| 3 | **Frontend** | `show-gy-frontend` | `t3.small` | 80/443 | Nginx + 정적 빌드 |
| 4 | **Admin** | `show-gy-admin` | `t3.small` | 80/443 (관리자 IP만) | Next.js + Grafana embed |
| 5 | **MariaDB** | (deploy/aws) | `t3.small` | 3306 (Backend SG만) | 단일 노드 |
| 6 | **Redis** | (deploy/aws) | `t3.small` | 6379 (Backend SG만) | 단일 노드 |

**서브넷**: 1~4는 public (혹은 ALB 뒤 private), 5~6은 private 권장.
**모든 인스턴스 공통**: SSM Session Manager용 IAM role(`AmazonSSMManagedInstanceCore`), node_exporter(:9100).

---

## 1. 공통 사전 준비 (1회)

- [ ] AWS 계정 + IAM 사용자 (`AdministratorAccess` 또는 EC2/IAM/SSM 권한)
- [ ] 리전: `ap-northeast-2` (서울)
- [ ] 키 페어 생성 (또는 SSM only — 권장)
- [ ] VPC: default VPC 사용 가능, 또는 신규 (10.0.0.0/16) — 6개 인스턴스가 모두 같은 VPC에 있어야 private 통신 가능
- [ ] IAM 인스턴스 프로파일: `ssm-managed-instance-profile` (정책: `AmazonSSMManagedInstanceCore`)
- [ ] 도메인 (선택): Route53 또는 외부 등록업체 + Let's Encrypt
- [ ] AWS CLI 로컬 설정 + 검증 (`aws sts get-caller-identity`)

---

## 2. show-gy-backend (Backend EC2)

### 2.1 코드 정리 (배포 전 필수, 아직 안 한 것)

| 우선 | 항목 | 위치 |
|---|---|---|
| 🟡 | `BASE_DIR` env 빈 문자열 폴백 | `core/document_path.py:8`, `core/profile_path.py:5` (`if os.getenv(...).strip() else ...`) |
| 🟡 | `profile_path.py` ↔ `document_path.py` 검증 패턴 통일 | `is_relative_to` 사용 |
| 🟡 | 파일 권한 명시 (`chmod 0o644`) | `document_router.py` 업로드 후 |
| 🟡 | `vector_repo` 백업 — daily cron으로 `storage/vectors/` → 별도 EBS 또는 S3 (S3 안 쓰면 daily snapshot) | 운영 |
| 🟢 | `print()` 잔존 제거 | `chatbot_service.py` 등 검색 후 |
| 🔴 | `schemas/chatbot_schema.py`의 `EditorSelectionRequest` 테스트 | `test/api/test_chatbot_editor.py` 신규 |

### 2.2 Dockerfile 보강

현재 `Dockerfile`은 단순 dev용. **prod용은 다음 항목 필요**:

- [ ] `--workers N` (Gunicorn `uvicorn.workers.UvicornWorker`) — CPU 코어수 기준
- [ ] non-root 사용자 (`USER appuser`)
- [ ] HEALTHCHECK 디렉티브 (`/api/v1/health` 엔드포인트 추가 필요)
- [ ] `.dockerignore`: `venv/`, `test/`, `*.md`, `storage/`
- [ ] 멀티스테이지 빌드로 이미지 크기 축소 (현재 `python:3.11-slim` 그대로)

권장 CMD:
```dockerfile
CMD ["gunicorn", "main:app", "-w", "4", "-k", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:8000"]
```

### 2.3 환경변수 (.env) — production 값으로 교체

| 키 | 개발 값 | 운영 값 |
|---|---|---|
| `MARIADB_HOST` | `localhost` | **MariaDB EC2의 private IP** (예: `10.0.1.20`) |
| `MARIADB_PORT` | `3306` | `3306` |
| `MARIADB_USERNAME` | `root` | 전용 앱 유저 (예: `showgy_app`) |
| `MARIADB_PASSWORD` | dev pw | 강력한 무작위 비번 (32+ chars) |
| `MARIADB_DATABASE` | `showgy` | `showgy` |
| `SECRET_KEY` | dev | **운영용 새로 생성** (`python -c 'import secrets; print(secrets.token_urlsafe(64))'`) |
| `ALGORITHM` | `HS256` | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | `30` (짧게) |
| `REFRESH_TOKEN_EXPIRE_MINUTES` | `1440` | `10080` (7d) |
| `REDIS_HOST` | `localhost` | **Redis EC2의 private IP** |
| `REDIS_PASSWORD` | (empty) | **반드시 설정** |
| `REDIS_SSL` | `false` | `false` (private network) |
| `SERVER_URL` | `http://localhost:8001` | **AI EC2 private IP** (예: `http://10.0.1.30:8001`) |
| `LLAMA_CLOUD_API_KEY` | dev | 운영 키 (또는 동일 키) |
| `SMTP_*`, `MANAGER_*` | dev | 운영 SMTP 자격 |
| `ENV` | (없음) | `production` ⚠️ **반드시 추가** (LangGraph가 RedisSaver로 전환됨) |
| `DOCUMENT_DIR` | (없음) | `/var/lib/showgy/documents` (별도 EBS 마운트 추천) |
| `IMAGE_DIR` | (없음) | `/var/lib/showgy/images` |
| `METRICS_ALLOWED_IPS` | `127.0.0.1,::1` | `127.0.0.1,::1` (Prometheus가 같은 호스트) |
| **CORS origins** | `localhost` | **Frontend 도메인** — `core/config.py` 또는 `main.py`의 CORS 설정 확인 |

### 2.4 EBS 추가 (문서 저장용)

- [ ] 50GB+ gp3 볼륨을 별도로 attach (`/dev/xvdf`)
- [ ] mkfs ext4 → mount `/var/lib/showgy/documents` → fstab 등록
- [ ] `chown appuser:appuser /var/lib/showgy && chmod 750`
- [ ] daily snapshot (AWS Backup 또는 cron + `aws ec2 create-snapshot`)

### 2.5 Nginx (리버스 프록시)

```nginx
server {
    listen 80;
    server_name api.showgy.example.com;
    return 301 https://$host$request_uri;
}
server {
    listen 443 ssl http2;
    server_name api.showgy.example.com;
    ssl_certificate /etc/letsencrypt/live/api.showgy.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/api.showgy.example.com/privkey.pem;

    client_max_body_size 50M;  # 업로드 50MB 제한과 일치

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }
}
```

- [ ] Let's Encrypt 발급 (`certbot --nginx -d api.showgy.example.com`)
- [ ] HSTS, gzip, rate limit 추가

### 2.6 systemd unit (Docker 안 쓰는 경우)

`/etc/systemd/system/showgy-backend.service`:
```ini
[Unit]
Description=SHOW-GY Backend
After=network.target
[Service]
User=appuser
WorkingDirectory=/opt/showgy/backend
EnvironmentFile=/opt/showgy/backend/.env
ExecStart=/opt/showgy/backend/venv/bin/gunicorn main:app -w 4 -k uvicorn.workers.UvicornWorker --bind 127.0.0.1:8000
Restart=on-failure
[Install]
WantedBy=multi-user.target
```

### 2.7 Prometheus 설정

`/etc/prometheus/prometheus.yml` 추가 항목:
```yaml
scrape_configs:
  - job_name: backend-app
    static_configs: [{ targets: ['127.0.0.1:8000'] }]
    metrics_path: /metrics
  - job_name: backend-node
    static_configs: [{ targets: ['127.0.0.1:9100'] }]
  - job_name: ai-server
    static_configs: [{ targets: ['<AI_EC2_PRIVATE_IP>:8001'] }]
    metrics_path: /metrics
  - job_name: ai-node
    static_configs: [{ targets: ['<AI_EC2_PRIVATE_IP>:9100'] }]
  - job_name: mariadb-node
    static_configs: [{ targets: ['<MARIADB_EC2_PRIVATE_IP>:9100'] }]
  - job_name: mariadb-exporter
    static_configs: [{ targets: ['<MARIADB_EC2_PRIVATE_IP>:9104'] }]
  - job_name: redis-node
    static_configs: [{ targets: ['<REDIS_EC2_PRIVATE_IP>:9100'] }]
  - job_name: redis-exporter
    static_configs: [{ targets: ['<REDIS_EC2_PRIVATE_IP>:9121'] }]
  - job_name: frontend-node
    static_configs: [{ targets: ['<FE_EC2_PRIVATE_IP>:9100'] }]
  - job_name: admin-node
    static_configs: [{ targets: ['<ADMIN_EC2_PRIVATE_IP>:9100'] }]
```

- [ ] Prometheus systemd 서비스 (또는 docker)
- [ ] 백엔드 SG: 9090 inbound from Admin EC2 SG (Grafana datasource)

### 2.8 DB 초기 마이그레이션

- [ ] `db_create.py` (또는 동등 스크립트) 실행 → 모든 테이블 생성
- [ ] 초기 admin/leader 사용자 시드
- [ ] (필요 시) Alembic 도입 — 현재 사용 안 함, 운영 들어가면 권장

### 2.9 부팅 후 smoke test
- [ ] `curl https://api.showgy.example.com/api/v1/auth/...` 200
- [ ] DB/Redis 연결 로그 확인
- [ ] `/metrics`는 외부에서 404, 내부(localhost)에서 200

---

## 3. show-gy-AI (AI Server EC2)

### 3.1 코드 정리

| 우선 | 항목 | 위치 |
|---|---|---|
| 🔴 | **Dockerfile 신규 작성** | 없음 |
| 🔴 | `requirements.txt` 중복 정리 | `langchain`, `langchain-classic`, `langchain-community` 중복 |
| 🟡 | LLM 모델명 환경변수화 | `core/config.py:60-61` (HEAVY_MODEL, LIGHT_MODEL) |
| 🟡 | `print()` → logger 일괄 교체 | `chatbot/nodes/`, `chatbot/sevice.py` |
| 🟢 | `chatbot/sevice.py` 오타 (`service.py`로 rename) | 운영 직전 |

### 3.2 Dockerfile 신규 작성

```dockerfile
FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential gcc && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . /app
RUN useradd -m appuser && chown -R appuser /app
USER appuser
EXPOSE 8001
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001", "--workers", "2"]
```

`.dockerignore`: `venv/`, `test/`, `*.md`, `__pycache__/`

### 3.3 .env (production)

| 키 | 운영 값 |
|---|---|
| `GROQ_API_KEY` | 운영 키 |
| `LLAMA_CLOUD_API_KEY` | 동일 키 |
| `OPEN_AI_API_KEY` | (사용 안 하면 빈 값) |
| `GOOGLE_SEARCH_*`, `NAVER_*`, `JINA_API_KEY` | 운영 키 |
| `MARIADB_*` | Backend와 동일 (필요 시 — AI도 DB 접근 시) |
| `REDIS_*` | Backend와 동일 |
| `ENV` | `production` ⚠️ **필수** (LangGraph RedisSaver 전환) |
| `SECRET_KEY` | Backend와 동일 (cross-server 토큰 검증 시) |

### 3.4 첫 부팅 시 모델 다운로드

- HuggingFace embedding 모델이 첫 호출 시 다운로드됨 → 디스크 5GB+ 필요
- [ ] EBS 30GB → 50GB로 증설 권장
- [ ] 첫 부팅 후 `curl http://127.0.0.1:8001/api/v1/evaluator/build-profile -d '{"text":"테스트"}'` 으로 워밍업

### 3.5 보안그룹

- Inbound: `8001` from Backend SG only
- Inbound: `9100` from Backend SG only (Prometheus)
- Inbound: `22` 없음 (SSM only)

### 3.6 systemd

`/etc/systemd/system/showgy-ai.service` — backend와 동일 패턴

---

## 4. show-gy-frontend (Frontend EC2)

### 4.1 코드 정리

| 우선 | 항목 | 위치 |
|---|---|---|
| 🔴 | **하드코딩된 BACKEND_URL 환경변수화** | `src/apis/client.ts:4` (`'http://localhost:7001'`) → `import.meta.env.VITE_BACKEND_URL` |
| 🔴 | **포트 불일치 확인** | 코드는 `7001`인데 backend Dockerfile은 `8000` — 둘 중 하나로 통일 필요 |
| 🟡 | `vite.config.ts` `base` 설정 (subpath 배포 시) | `vite.config.ts` |
| 🟡 | Production 빌드 환경변수 확인 (`.env.production`) | 신규 |
| 🟢 | 사용 안 하는 dev dependencies 정리 | `package.json` |

### 4.2 빌드

- [ ] `.env.production` 작성:
  ```
  VITE_BACKEND_URL=https://api.showgy.example.com
  ```
- [ ] `npm ci && npm run build` → `dist/` 생성
- [ ] `dist/`를 EC2의 `/var/www/showgy-frontend/`로 배포 (rsync 또는 scp via SSM)

### 4.3 Nginx 정적 서빙

```nginx
server {
    listen 80;
    server_name showgy.example.com;
    return 301 https://$host$request_uri;
}
server {
    listen 443 ssl http2;
    server_name showgy.example.com;
    root /var/www/showgy-frontend;
    index index.html;

    ssl_certificate /etc/letsencrypt/live/showgy.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/showgy.example.com/privkey.pem;

    # SPA fallback
    location / {
        try_files $uri $uri/ /index.html;
    }
    # 정적 자원 캐시
    location ~* \.(js|css|woff2|png|svg|jpg)$ {
        expires 30d;
        add_header Cache-Control "public, immutable";
    }
}
```

### 4.4 CORS

- Backend `main.py`의 `allow_origins`에 `https://showgy.example.com` 추가 필수
- 쿠키 기반 JWT 사용 중이므로 `credentials: true` + 정확한 origin (와일드카드 X)

### 4.5 보안그룹

- Inbound: `80, 443` from `0.0.0.0/0`
- Inbound: `9100` from Backend SG (Prometheus)

---

## 5. show-gy-admin (Admin EC2)

### 5.1 코드 정리

| 우선 | 항목 | 위치 |
|---|---|---|
| 🔴 | API URL 환경변수화 (Backend `/metrics` 엔드포인트) | `components/ChatbotAnalytics.tsx` 등 |
| 🔴 | Grafana iframe URL 환경변수화 | `components/GrafanaDashboard.tsx` |
| 🟡 | `next.config.ts`에 production 도메인 화이트리스트 | Next 14+ image domains |
| 🟡 | 관리자 인증 추가 (현재 없음) | 신규 — 최소한 nginx basic auth |

### 5.2 Dockerfile 신규 작성

```dockerfile
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:20-alpine
WORKDIR /app
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/public ./public
COPY --from=builder /app/package*.json ./
COPY --from=builder /app/node_modules ./node_modules
EXPOSE 3000
CMD ["npm", "start"]
```

### 5.3 환경변수 (`.env.local` / Next.js)

```
NEXT_PUBLIC_BACKEND_METRICS_URL=https://api.showgy.example.com/metrics
NEXT_PUBLIC_GRAFANA_URL=https://grafana.showgy.example.com
GRAFANA_ADMIN_USER=admin
GRAFANA_ADMIN_PASSWORD=<강력한 비번>
```

### 5.4 Grafana 설치 (Admin EC2 안)

- [ ] Grafana OSS 설치 (`apt install grafana`)
- [ ] datasource: Prometheus URL = `http://<BACKEND_PRIVATE_IP>:9090`
- [ ] Backend SG에 Admin EC2 → 9090 inbound 추가
- [ ] Grafana auth: admin only, anonymous 차단
- [ ] iframe embed 허용 설정 (`grafana.ini` `[security] allow_embedding = true`, `[auth.anonymous]` enabled로 dashboard만 read-only 노출 OR auth proxy)

### 5.5 보안그룹

- Inbound: `80, 443` from **관리자 IP만** (CIDR 화이트리스트)
- Inbound: `3000` (Next.js dev) 차단
- Inbound: `9100` from Backend SG

---

## 6. MariaDB EC2

> 상세 user-data 스크립트는 `deploy/aws/user_data_mariadb.sh` (별도 작성 예정)

### 6.1 user-data 시 자동 설치 항목
- [ ] `mariadb-server` (apt)
- [ ] `mysqld_exporter` (Prometheus)
- [ ] `node_exporter`
- [ ] `bind-address = 0.0.0.0` (또는 private IP) — public IP X
- [ ] 강력한 root 비번 자동 생성 → `/root/.mariadb_root_pw`
- [ ] 앱 전용 유저 생성 (`showgy_app`@`<BACKEND_PRIVATE_IP>` only)
- [ ] DB 생성 (`CREATE DATABASE showgy CHARACTER SET utf8mb4`)

### 6.2 보안그룹
- Inbound: `3306` from Backend SG only
- Inbound: `9104` from Backend SG (mysqld_exporter)
- Inbound: `9100` from Backend SG (node_exporter)
- Inbound: 그 외 전부 X
- Outbound: `0.0.0.0/0:443` (apt update / SSM 통신)

### 6.3 백업
- [ ] `mysqldump` cron daily → `/var/backups/mariadb/`
- [ ] EBS daily snapshot
- [ ] 백업 보존 7일

### 6.4 튜닝 (`/etc/mysql/mariadb.conf.d/50-server.cnf`)
- `innodb_buffer_pool_size = 1G` (t3.small 기준)
- `max_connections = 100`
- `slow_query_log = 1`

---

## 7. Redis EC2

> 상세 user-data 스크립트는 `deploy/aws/user_data_redis.sh` (별도 작성 예정)

### 7.1 user-data 자동 설치
- [ ] `redis-server` (apt)
- [ ] `redis_exporter`
- [ ] `node_exporter`
- [ ] `bind 0.0.0.0` (또는 private IP)
- [ ] `protected-mode no` (요구비번으로 대체)
- [ ] `requirepass <강력한 무작위 비번>`
- [ ] `maxmemory 1gb`, `maxmemory-policy allkeys-lru`
- [ ] AOF 활성화: `appendonly yes`, `appendfsync everysec`

### 7.2 보안그룹
- Inbound: `6379` from Backend SG only
- Inbound: `9121` from Backend SG (redis_exporter)
- Inbound: `9100` from Backend SG (node_exporter)
- Outbound: `0.0.0.0/0:443`

### 7.3 백업
- [ ] AOF + EBS snapshot daily

---

## 8. 크로스 컷팅 (Cross-cutting)

### 8.1 DNS / 도메인
- [ ] `api.showgy.example.com` → Backend EC2 EIP
- [ ] `showgy.example.com` → Frontend EC2 EIP
- [ ] `admin.showgy.example.com` → Admin EC2 EIP
- [ ] `grafana.showgy.example.com` → Admin EC2 EIP (또는 별도)

### 8.2 SSL
- [ ] Let's Encrypt + certbot (각 nginx 호스트마다)
- [ ] auto-renew cron 확인 (`certbot renew --dry-run`)

### 8.3 로그 수집 (선택)
- [ ] CloudWatch Logs agent (EC2 → CW)
- [ ] 또는 promtail + Loki (Grafana 통합)

### 8.4 백업 종합
| 대상 | 방법 | 빈도 |
|---|---|---|
| MariaDB | mysqldump + EBS snapshot | daily |
| Redis | AOF + EBS snapshot | daily |
| 문서 EBS (Backend) | EBS snapshot | daily |
| 벡터 인덱스 | `storage/vectors/` cron rsync → 별도 EBS | hourly |

### 8.5 시크릿 관리
- 단기: `.env` 파일 (chmod 600, root만 접근)
- 중장기: AWS Systems Manager Parameter Store 또는 Secrets Manager

### 8.6 CI/CD (선택)
- 단기: 수동 배포 (`git pull && systemctl restart showgy-backend`)
- 중장기: GitHub Actions → SSM RunCommand로 배포

### 8.7 모니터링 알림 (선택)
- Alertmanager → Slack/Email
- 핵심 알림: 디스크 80%, MariaDB down, Redis down, 5xx rate

---

## 9. 배포 순서 (의존성 그래프)

```
1. MariaDB EC2 → 부팅 + DB/유저 생성
2. Redis EC2 → 부팅 + 비번 설정
        ↓
3. AI Server EC2 → .env에 위 IP 입력 → 부팅
        ↓
4. Backend EC2  → .env에 MariaDB/Redis/AI IP 모두 입력 → DB migration → 부팅
        ↓
5. Frontend EC2 → .env.production에 Backend URL → 빌드 → Nginx 배포
        ↓
6. Admin EC2 → Grafana 설정 (Backend SG 9090 inbound 추가) → 부팅
        ↓
7. SG inbound 최종 락다운 (각 인스턴스에서 source SG로만 허용)
```

각 단계 사이마다:
- [ ] smoke test
- [ ] Prometheus target up 확인 (`http://<backend>:9090/targets`)
- [ ] Grafana dashboard에서 메트릭 수집 확인

---

## 10. 최종 검증 체크리스트

### 10.1 기능 smoke test
- [ ] 회원가입 → 로그인 → 쿠키 설정 확인
- [ ] 팀 생성 → 멤버 초대
- [ ] PDF 업로드 → extraction 성공 → DocumentProfile 생성 확인
- [ ] 챗봇 호출 (각 7개 intent: SUMMARY/QA/MAIN_TOPIC/NEGATIVE_SELECTION/EDIT_DOCUMENT/GENERAL_CHAT/EXCEPTION)
- [ ] 문서 편집 → start-editing → 저장 → status 변경
- [ ] 문서 휴지통 → restore → 영구 삭제
- [ ] 평가 엔드포인트 (placeholder 응답이라도 OK)

### 10.2 보안 검증
- [ ] `/metrics` 외부 접근 → 404
- [ ] DB/Redis EC2 public IP에서 접근 → timeout (SG로 차단)
- [ ] 다른 팀 문서 ID로 접근 → 404 (IDOR 방어)
- [ ] alg=none JWT → 거절
- [ ] CORS: 임의 origin → preflight 거절

### 10.3 인프라 검증
- [ ] 모든 EC2의 9100 (node_exporter) → Prometheus에서 UP
- [ ] MariaDB 9104, Redis 9121 → UP
- [ ] Grafana dashboard 4개 패널 (Backend, AI, MariaDB, Redis) 데이터 수신
- [ ] EBS snapshot 자동 실행 확인
- [ ] systemd service auto-restart 검증 (`systemctl restart` 후 자동 재시작)

### 10.4 운영 준비
- [ ] 관리자 콘솔 접근 가능
- [ ] 로그 위치 문서화
- [ ] 장애 대응 runbook 작성
- [ ] 백업 복구 1회 리허설
- [ ] DNS TTL 단축 (롤백 대비)

---

## 부록 A: 인스턴스별 포트 정리

| 인스턴스 | 외부 노출 | 내부 (다른 EC2에서) | 로컬 only |
|---|---|---|---|
| Backend | 80, 443 | 8000 (from Nginx), 9090 (from Admin), 9100 (from Backend itself for Prom) | — |
| AI Server | — | 8001 (from Backend), 9100 (from Backend) | — |
| Frontend | 80, 443 | 9100 (from Backend) | — |
| Admin | 80, 443 (관리자 IP만) | 9100 (from Backend) | 3000 (Next dev) |
| MariaDB | — | 3306, 9104, 9100 (from Backend) | — |
| Redis | — | 6379, 9121, 9100 (from Backend) | — |

## 부록 B: 알려진 한계

| 항목 | 내용 |
|---|---|
| 평가 모델 API | 외부 담당자 대기 — `document_router.py:178` placeholder |
| Groq TPM 6000 | 긴 논문 처리 시 rate limit — chunking 필요 |
| 수식/다이어그램 편집 | 의도적 미지원 — 수식은 LlamaParse로 추출만, 편집은 read-only |
| Background task 영속성 | FastAPI BackgroundTasks는 프로세스 재시작 시 손실 — 운영 중요 작업은 외부 큐로 이전 권장 (Celery/RQ) |
| LangGraph local checkpointer | `ENV != production` 일 때 메모리 — production은 RedisSaver 자동 사용 |

## 부록 C: 롤백 전략

1. 새 버전 배포 전 EBS snapshot
2. systemd로 운영 중이면 이전 venv 백업 (`/opt/showgy/backend.bak/`)
3. DB 마이그레이션이 있는 경우 dump 먼저 확보
4. DNS TTL 60s로 단축 → 문제 시 이전 IP로 즉시 스위치
