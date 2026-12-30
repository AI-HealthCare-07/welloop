#!/bin/bash
set -eo pipefail

COLOR_GREEN=$(tput setaf 2)
COLOR_BLUE=$(tput setaf 4)
COLOR_RED=$(tput setaf 1)
COLOR_NC=$(tput sgr0)

cd "$(dirname "$0")/.."
source ./envs/.prod.env

# ---------- 도커 이미지 빌드 및 푸시 함수 ----------
build_and_push () {
  local docker_user=$1
  local docker_repo=$2
  local name=$3
  local tag=$4
  local dockerfile=$5
  local context=$6
  local tag_base=""

  if [[ "$name" == "FastAPI" ]]; then
    tag_base="app"
  else
    tag_base="ai"
  fi
  echo "${COLOR_BLUE}${name} Docker Image Build Start.${COLOR_NC}"
  docker build --platform linux/amd64 -t ${docker_user}/${docker_repo}:${tag_base}-${tag} -f ${dockerfile} ${context}

  echo "${COLOR_BLUE}${name} Docker Image Push Start.${COLOR_NC}"
  docker push ${docker_user}/${docker_repo}:${tag_base}-${tag}

  echo "${COLOR_GREEN}${name} Done.${COLOR_NC}"
  echo ""
}

# ---------- Docker login Prompt ----------
echo "${COLOR_BLUE}도커 유저네임과 비밀번호(PAT)을 입력해주세요.${COLOR_NC}"
read -p "username: " docker_user
read -p "password: " docker_pw
echo ""


# ---------- Docker Login ----------
echo "${COLOR_BLUE}Docker login${COLOR_NC}"
if ! docker login -u ${docker_user} -p ${docker_pw} ; then
  echo "${COLOR_RED}도커 로그인에 실패했습니다. 도커 유저네임과 비밀번호를 확인해주세요.${COLOR_NC}"
fi
echo "${COLOR_GREEN}도커 로그인 성공!${COLOR_NC}"
echo ""

# ---------- Docker Repository Input Prompt ----------
echo "${COLOR_BLUE}도커 이미지를 업로드할 레포지토리 이름을 입력해주세요.${COLOR_NC}"
read -p "Docker Repository Name: " docker_repo
echo ""

# ---------- Select Prompt ----------
echo "${COLOR_BLUE}배포 전 빌드 & 푸시할 이미지를 선택하세요(복수선택 가능, 띄어쓰기로 구분)${COLOR_NC}"
echo "1) fastapi"
echo "2) ai_worker"
echo "3) frontend (내 PC에서 빌드해 EC2로 올려요)"
read -p "선택 (예: 1 2): " selections
echo ""


# ---------- Docker Image Build & Push ----------
DEPLOY_SERVICES=()
DEPLOY_FRONTEND=""

for choice in $selections; do
  case $choice in
    1)
      echo "${COLOR_BLUE}FastAPI 앱의 배포 버젼을 입력하세요(ex. v1.0.0)${COLOR_NC}"
      read -p "FastAPI 앱 버젼: " fastapi_version
      build_and_push ${docker_user} ${docker_repo} "FastAPI" ${fastapi_version} "app/Dockerfile" "."
      DEPLOY_SERVICES+=("fastapi")
      ;;
    2)
      echo "${COLOR_BLUE}AI-worker 앱의 배포 버젼을 입력하세요(ex. v1.0.0)${COLOR_NC}"
      read -p "AI-worker 앱 버젼: " ai_version
      build_and_push ${docker_user} ${docker_repo} "AI Worker" ${ai_version} "ai_worker/Dockerfile" "."
      DEPLOY_SERVICES+=("ai-worker")
      ;;
    3)
      echo "${COLOR_BLUE}Frontend Build Start.${COLOR_NC}"
      # 실제 서버 모드로 빌드해요. 값을 직접 넘겨 각자의 frontend/.env.local이 운영 빌드에 섞이지 않게 해요.
      # 시연 계정은 자동 배포(deploy.yml)의 Actions 변수 DEMO_EMAILS와 같게 실행할 때 넘겨요: DEMO_EMAILS=test@naver.com ./scripts/deployment.sh
      (cd frontend && npm ci && VITE_USE_MOCK=false VITE_ROUTER= VITE_DEMO_EMAILS="${DEMO_EMAILS:-}" npm run build)
      echo "${COLOR_GREEN}Frontend Done.${COLOR_NC}"
      echo ""
      DEPLOY_FRONTEND="1"
      DEPLOY_SERVICES+=("nginx")
      ;;
    *)
      echo "${COLOR_RED}잘못된 선택입니다: $choice${COLOR_NC}"
      exit 1
      ;;
  esac
done

echo "${COLOR_GREEN}모든 선택된 이미지 빌드 & 푸시 완료! 🎉${COLOR_NC}"
echo "${COLOR_BLUE}배포 대상 서비스: ${DEPLOY_SERVICES[*]}${COLOR_NC}"
echo ""

# ---------- SSH 접속 정보 입력 prompt ----------
echo "${COLOR_BLUE}EC2 인스턴스 생성시 발급받은 ssh key 파일의 파일명을 입력하세요.(ex. ai_health_key.pem)${COLOR_NC}"
read -p "SSH 키 파일명: " ssh_key_file
echo ""

echo "${COLOR_BLUE}EC2 인스턴스의 IP를 입력하세요.${COLOR_NC}"
read -p "EC2-IP: " ec2_ip
echo ""

echo "${COLOR_BLUE}배포중인 서버의 https 여부를 선택하세요.${COLOR_NC}"
echo "1) http 사용중"
echo "2) https 사용중"
read -p "선택(ex. 1): " is_https
echo ""

# ---------- EC2 내에 배포 준비 파일 복사  ----------
scp -i ~/.ssh/${ssh_key_file} envs/.prod.env ubuntu@${ec2_ip}:~/project/.env
scp -i ~/.ssh/${ssh_key_file} infra/docker/docker-compose.prod.yml ubuntu@${ec2_ip}:~/project/docker-compose.yml
# nginx 설정은 임시 파일에 채워서 올려요. 레포 파일을 고치지 않아서 배포 뒤 되돌릴 필요가 없어요(sed -i는 Mac·Windows 문법이 달라요).
nginx_conf=$(mktemp)
if [[ "$is_https" == "1" ]] ; then
  # ---------- prod_http.conf 파일의 server_name 자동 수정 ----------
  sed "s/server_name .*/server_name ${ec2_ip};/g" infra/nginx/prod_http.conf > "$nginx_conf"
else
  echo "${COLOR_BLUE} 사용중인 도메인을 입력하세요. (ex. api.ozcoding.site)${COLOR_NC}"
  read -p "Domain: " domain
  # ---------- prod_https.conf 파일의 server_name, ssl_certificate 자동 수정 ----------
  sed -e "s/server_name .*/server_name ${domain};/g" \
      -e "s|/etc/letsencrypt/live/[^/]*|/etc/letsencrypt/live/${domain}|g" \
      infra/nginx/prod_https.conf > "$nginx_conf"
fi
scp -i ~/.ssh/${ssh_key_file} "$nginx_conf" ubuntu@${ec2_ip}:~/project/nginx/default.conf
rm -f "$nginx_conf"

# ---------- 프론트 빌드 결과 업로드 ----------
if [[ -n "$DEPLOY_FRONTEND" ]] ; then
  echo "${COLOR_BLUE}Frontend Upload Start.${COLOR_NC}"
  # 폴더는 지우지 않고 내용만 바꿔요. 폴더를 새로 만들면 nginx 컨테이너가 예전 폴더를 계속 바라봐요.
  # chown: compose가 먼저 폴더를 만들면 root 소유가 되어 올릴 수 없어서요.
  tar -C frontend/dist -cf - . | ssh -i ~/.ssh/${ssh_key_file} ubuntu@${ec2_ip} \
    "mkdir -p ~/project/frontend && sudo chown ubuntu:ubuntu ~/project/frontend \
     && find ~/project/frontend -mindepth 1 -delete && tar -xf - -C ~/project/frontend"
  echo "${COLOR_GREEN}Frontend Upload Done.${COLOR_NC}"
  echo ""
fi

# ---------- EC2 배포 자동화  ----------
echo "${COLOR_BLUE}EC2 인스턴스에 SSH 접속을 시도합니다.${COLOR_NC}"
chmod 400 ~/.ssh/${ssh_key_file}
ssh -i ~/.ssh/${ssh_key_file} ubuntu@${ec2_ip} \
  "DOCKER_USERNAME=${docker_user} \
   DOCKER_PAT=${docker_pw} \
   DEPLOY_SERVICES='${DEPLOY_SERVICES[*]}' \
   bash -s" << 'EOF'
  set -e
  cd project

  echo "Docker login"
  docker login -u "$DOCKER_USERNAME" -p "$DOCKER_PAT"

  echo "Deploying services: $DEPLOY_SERVICES"
  docker compose up -d --pull always --no-deps $DEPLOY_SERVICES

  # 위에서 올린 nginx 설정(default.conf)은 컨테이너를 다시 만들지 않으면 읽지 않아서 다시 읽게 해요.
  # exec는 표준입력을 가져가서, </dev/null이 없으면 아래 명령(이미지 정리)이 실행되지 않아요.
  docker compose exec -T nginx nginx -s reload </dev/null || echo "nginx 설정을 다시 읽지 못했어요. docker compose logs nginx 를 확인하세요."

  docker image prune -af
EOF

echo "✅ Deployment finished."
