#!/bin/bash
# Einmalig in der AWS CloudShell (eu-central-1): erlaubt CircleCI, Quarto und Purl per OIDC zu deployen, ohne
# gespeicherte AWS-Schlüssel. Aufruf: setup-circleci-deploy.sh <CircleCI-Organization-ID>
# - OIDC-Provider der CircleCI-Organisation
# - je Repo eine Rolle, nur aus main des Repos annehmbar, darf nur die CDK-Bootstrap-Rollen übernehmen und /ci/<repo>/* lesen
# - Deploy-Werte (bisher GitHub-Secrets) aus den laufenden Stacks nach SSM, ohne sie auszugeben
# Lässt sich gefahrlos mehrfach ausführen.
set -euo pipefail
export AWS_REGION=eu-central-1 AWS_DEFAULT_REGION=eu-central-1
ORG=${1:?CircleCI Organization ID fehlt}
[[ $ORG =~ ^[0-9a-f-]{36}$ ]] || { echo "Das ist keine Organization ID: $ORG"; exit 1; }
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
ISSUER="oidc.circleci.com/org/$ORG"
PROVIDER="arn:aws:iam::$ACCOUNT:oidc-provider/$ISSUER"

aws iam get-open-id-connect-provider --open-id-connect-provider-arn "$PROVIDER" >/dev/null 2>&1 ||
  aws iam create-open-id-connect-provider --url "https://$ISSUER" --client-id-list "$ORG" >/dev/null
echo "OIDC-Provider: ok"

role() { # Repo
  local name="$1-circleci-deploy" repo="github.com/daviddimitrov/$1" trust policy
  trust=$(cat <<JSON
{"Version": "2012-10-17", "Statement": [{
  "Effect": "Allow",
  "Principal": {"Federated": "$PROVIDER"},
  "Action": "sts:AssumeRoleWithWebIdentity",
  "Condition": {
    "StringEquals": {"$ISSUER:aud": "$ORG"},
    "StringLike": {"$ISSUER:sub": "org:$ORG:project:*:user:*:checkout-source:$repo:checkout-ref:refs/heads/main:config-source:$repo:config-ref:refs/heads/main"}
  }
}]}
JSON
)
  policy=$(cat <<JSON
{"Version": "2012-10-17", "Statement": [
  {"Effect": "Allow", "Action": "sts:AssumeRole", "Resource": "arn:aws:iam::$ACCOUNT:role/cdk-*"},
  {"Effect": "Allow", "Action": "ssm:GetParameter", "Resource": "arn:aws:ssm:$AWS_REGION:$ACCOUNT:parameter/ci/$1/*"},
  {"Effect": "Allow", "Action": "ssm:PutParameter", "Resource": "arn:aws:ssm:$AWS_REGION:$ACCOUNT:parameter/ci/$1/deployed"}
]}
JSON
)
  if aws iam get-role --role-name "$name" >/dev/null 2>&1; then
    aws iam update-assume-role-policy --role-name "$name" --policy-document "$trust"
  else
    aws iam create-role --role-name "$name" --assume-role-policy-document "$trust" >/dev/null
  fi
  aws iam put-role-policy --role-name "$name" --policy-name deploy --policy-document "$policy"
  echo "Rolle $name: ok"
}
role quarto
role nook

# Wert einer Umgebungsvariable aus den Lambdas eines Stacks, die erste nicht leere
env_of() { # Stack Variable
  local fn value
  for fn in $(aws cloudformation list-stack-resources --stack-name "$1" \
    --query "StackResourceSummaries[?ResourceType=='AWS::Lambda::Function'].PhysicalResourceId" --output text); do
    value=$(aws lambda get-function-configuration --function-name "$fn" --query "Environment.Variables.$2" --output text)
    if [ -n "$value" ] && [ "$value" != None ]; then printf %s "$value"; return; fi
  done
}
save() { # Repo Name Wert Pflicht
  if [ -z "$3" ]; then
    echo "/ci/$1/$2: nicht gefunden"
    [ "$4" = optional ] || { echo "Abbruch, dieser Wert ist nötig"; exit 1; }
    # SSM kennt keine leeren Werte
    set -- "$1" "$2" "-" "$4"
  fi
  aws ssm put-parameter --name "/ci/$1/$2" --value "$3" --type SecureString --overwrite >/dev/null
  echo "/ci/$1/$2: ok"
}

save quarto TMDB_TOKEN "$(env_of ElevenMinutesStack TMDB_TOKEN)" pflicht
save quarto HAUSHALT_USER "$(env_of ElevenMinutesStack HAUSHALT_USER)" pflicht
save quarto FINANZEN_USERS "$(env_of Haushaltsgeld ALLOWED_USERS)" pflicht

# Konten mit Rolle als name:rolle:mail, wie bisher in QUARTO_KONTEN
POOL=$(aws ssm get-parameter --name /quarto/cognito/user-pool-id --query Parameter.Value --output text)
konten=""
for rolle in $(aws cognito-idp list-groups --user-pool-id "$POOL" --query 'Groups[].GroupName' --output text); do
  while read -r name mail; do
    [ -z "$name" ] || [ "$name" = None ] || konten="$konten${konten:+,}$name:$rolle:$mail"
  done < <(aws cognito-idp list-users-in-group --user-pool-id "$POOL" --group-name "$rolle" \
    --query "Users[].[Username, Attributes[?Name=='email']|[0].Value]" --output text)
done
save quarto QUARTO_KONTEN "$konten" pflicht

save nook GOOGLE_BOOKS_KEY "$(env_of Nook GOOGLE_BOOKS_KEY)" pflicht
save nook NOOK_START_INVITE "$(env_of Nook NOOK_START_INVITE)" optional
save nook NOOK_IMPORT "$(env_of Nook NOOK_IMPORT)" optional

# Stand, der gerade live ist. Danach pflegt ihn der Deploy selbst.
aws ssm get-parameter --name /ci/quarto/deployed >/dev/null 2>&1 ||
  aws ssm put-parameter --name /ci/quarto/deployed --type String --value 1651a5f >/dev/null
echo "Fertig."
