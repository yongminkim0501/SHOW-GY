# show-gy-backend

# 프로젝트 설치 가이드

## 처음 해야 할 일
#### 설치하고 싶은 폴더 등을 만든 후 해당 폴더에 들어가서
```bash
git clone https://github.com/SHOW-GY/show-gy-backend
```#### 현재 위치한 브랜치가 main 브랜치일텐데 이건 배포용으로 쓸 예정이라 일단 develop 브랜치로 이동해야합니다
```bash
git checkout develop
```
#### 개발을 위해선 feat: @ 라는 이름으로 진행하게 될 거 같은데, 아직까지는 백로그 이름을 정하지 않아서 학습 용으로는 develop 브랜치를 이용하시면 됩니다
##### 하지만, 일단 브랜치 새로 만드는 방법을 알려드리면 아래와 같고 실제 이용 시, [] 제외하고 브랜치 이름만 입력하시면 됩니다.
```bash
git checkout -b [브랜치 이름]
git checkout -b feat/어쩌구저쩌구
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

#### Jenkin CI/CD 확인 용 커밋 2
