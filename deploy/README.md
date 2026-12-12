# 로컬 실행

저장소 루트에서 실행합니다. 프런트는 Vite로 실행하고 API, AI, MariaDB, Redis는 Compose로 관리합니다.

## 서버

1. `cp deploy/.env.docker.example deploy/.env.docker`로 로컬 설정을 만듭니다.
2. `SECRET_KEY`와 `MYSQL_ROOT_PASSWORD`에는 각각 다른 임의의 긴 값을 설정합니다. `MARIADB_PASSWORD`와 `MYSQL_PASSWORD`에는 동일한 앱 전용 비밀번호를 입력합니다.
3. 사용할 모델과 외부 서비스에 맞춰 [AI 환경 변수](../AI/.env.example)와 메일 계정을 설정합니다. 키가 없는 기능은 동작하지 않을 수 있습니다.
4. `docker compose up -d --build`로 실행하고 [API 문서](http://localhost:7001/docs)를 확인합니다.

관리자 화면은 `docker compose --profile admin up -d --build`로 추가할 수 있습니다. 주소는 http://localhost:3000 입니다. 관리자 API는 기본적으로 비활성화됩니다. 기존 클라이언트는 빌드 시 토큰을 노출하므로 운영용 관리자 토큰을 넣지 마세요.

## 프런트엔드

```sh
cd frontend
cp .env.example .env.local
npm ci
npm run dev
```

`.env.local`에서 `VITE_BACKEND_URL=http://localhost:7001`을 사용합니다. 정적 파일을 검증할 때는 `npm run build -- --outDir dist`로 기존 docs 폴더 변경을 피할 수 있습니다.

서버를 중지하려면 루트에서 `docker compose --profile admin down`을 실행합니다. 팀의 운영 설정, 개인 키, 데이터베이스와 검색용 벡터 파일은 포함하지 않습니다.
