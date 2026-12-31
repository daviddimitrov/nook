#!/bin/bash
# Deployt Purl. Secrets liegen in SSM /ci/nook/*, angelegt von infra/setup-circleci-deploy.sh.
set -euo pipefail
export AWS_REGION=eu-central-1 AWS_DEFAULT_REGION=eu-central-1
pip install -q awscli

# Temporäre AWS-Zugangsdaten per OIDC, nichts davon ausgeben
creds=$(aws sts assume-role-with-web-identity --role-arn arn:aws:iam::035192536335:role/nook-circleci-deploy \
  --role-session-name "circleci-${CIRCLE_BUILD_NUM:-deploy}" --web-identity-token "$CIRCLE_OIDC_TOKEN_V3" \
  --duration-seconds 3600 --query 'Credentials.[AccessKeyId,SecretAccessKey,SessionToken]' --output text)
read -r AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN <<<"$creds"
export AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
CDK_DEFAULT_ACCOUNT=$(aws sts get-caller-identity --query Account --output text)

# "-" steht für leer, SSM kennt keine leeren Werte
param() { aws ssm get-parameter --name "/ci/nook/$1" --with-decryption --query Parameter.Value --output text | sed 's/^-$//'; }

# Ein älterer Stand darf keinen neueren überschreiben. Derselbe Stand darf noch mal, z. B. nach neuen Secrets.
head=$(git rev-parse HEAD)
last=$(param deployed 2>/dev/null || true) # fehlt vor dem ersten Lauf
if [ "$head" != "$last" ] && git merge-base --is-ancestor "$head" "$last" 2>/dev/null; then
  echo "Neuerer Stand $last ist schon live"
  exit 0
fi

GOOGLE_BOOKS_KEY=$(param GOOGLE_BOOKS_KEY)
NOOK_START_INVITE=$(param NOOK_START_INVITE)
NOOK_IMPORT=$(param NOOK_IMPORT)
export CDK_DEFAULT_ACCOUNT GOOGLE_BOOKS_KEY NOOK_START_INVITE NOOK_IMPORT

pip install -q -r infra/requirements.txt
cd infra
npx --yes aws-cdk@2 deploy --all --require-approval never --outputs-file cdk-outputs.json

url=$(python3 -c "import json;print(json.load(open('cdk-outputs.json'))['Nook']['SiteUrl'])")
curl -fsS "$url/config.json" >/dev/null
code=$(curl -s -o /dev/null -w '%{http_code}' "$url/api/books")
echo "API ohne Token: $code"
test "$code" = 401

aws ssm put-parameter --name /ci/nook/deployed --value "$head" --type String --overwrite >/dev/null
echo "Live: $head"
