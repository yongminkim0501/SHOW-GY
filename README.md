# show-gy-backend

# 프로젝트 설치 가이드

## 처음 해야 할 일
#### 설치하고 싶은 폴더 등을 만든 후 해당 폴더에 들어가서
```bash
git clone https://github.com/SHOW-GY/show-gy-backend
```

## 가상환경 생성
#### pycharm, vscode 등으로 터미널을 열어서
```bash
python3 -m venv venv
source venv/bin/activate
```

## 패키지 설치
```bash
pip install -r requirements.txt
```

**주의:** git commit, push 할 때, `.venv`,`venv`,`.env` 등이 올라가면 안됩니다.
