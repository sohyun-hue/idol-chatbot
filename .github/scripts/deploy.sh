set -eu

sha=$1
deployed_at=$2
registry_user=$3
IFS= read -r registry_token
cd "$HOME/idol-chatbot"

# 기존 작업을 덮어쓰지 않고, 현재 main이 아닌 오래된 배포는 중단합니다.
test -z "$(git status --porcelain --untracked-files=no)"
git fetch origin main
test "$(git rev-parse origin/main)" = "$sha"
git checkout --detach "$sha"

# 로그인 정보는 이 배포 동안에만 챗봇 폴더의 임시 디렉터리에 둡니다.
DOCKER_CONFIG=$(mktemp -d "$PWD/.deploy-docker.XXXXXX")
export DOCKER_CONFIG
trap 'rm -rf "$DOCKER_CONFIG"' EXIT
printf '%s' "$registry_token" | docker login ghcr.io -u "$registry_user" --password-stdin
unset registry_token

printf 'IMAGE_TAG=%s\nGIT_SHA=%s\nDEPLOYED_AT=%s\n' "$sha" "$sha" "$deployed_at" > .deploy-metadata
docker compose --env-file .deploy-metadata pull app
docker compose --env-file .deploy-metadata run --rm --no-deps nginx nginx -t
docker compose --env-file .deploy-metadata up -d --no-build app
docker compose --env-file .deploy-metadata up -d --no-build --no-deps --force-recreate nginx

curl -fsS --retry 12 --retry-delay 2 --retry-all-errors http://127.0.0.1:8001/health |
  python3 -c 'import json,sys; assert json.load(sys.stdin)["status"] == "ok"'
curl -fsS --retry 12 --retry-delay 2 --retry-all-errors http://127.0.0.1:8001/version |
  python3 -c 'import json,sys; assert json.load(sys.stdin)["git_sha"] == sys.argv[1]' "$sha"
