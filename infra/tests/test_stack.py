import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Match, Template

from stacks.nook_stack import DOMAIN, OLD_DOMAIN, NookStack


@pytest.fixture(scope="module")
def template() -> Template:
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("HOSTED_ZONE_ID", "Z0000000TEST")
        app = cdk.App()
        stack = NookStack(app, "Test", env=cdk.Environment(account="123456789012", region="eu-central-1"))
        return Template.from_stack(stack)


def test_tabelle_geschuetzt_mit_ttl(template):
    template.has_resource(
        "AWS::DynamoDB::GlobalTable",
        {
            "DeletionPolicy": "Retain",
            "Properties": Match.object_like({"TimeToLiveSpecification": {"AttributeName": "expires", "Enabled": True}}),
        },
    )


def test_registrieren_nur_mit_einladung_ohne_mfa(template):
    template.has_resource_properties(
        "AWS::Cognito::UserPool",
        {
            "MfaConfiguration": "OFF",
            "AdminCreateUserConfig": {"AllowAdminCreateUserOnly": False},
            "LambdaConfig": {"PreSignUp": Match.any_value()},
            "AliasAttributes": ["email"],
            "UsernameConfiguration": {"CaseSensitive": False},
        },
    )


def test_api_mit_login_ausser_einladung_und_session(template):
    routes = template.find_resources("AWS::ApiGatewayV2::Route")
    auth = {r["Properties"]["RouteKey"]: r["Properties"].get("AuthorizationType", "NONE") for r in routes.values()}
    assert auth == {"ANY /api/{proxy+}": "JWT", "GET /api/invite/{code}": "NONE", "POST /api/auth/{proxy+}": "NONE"}


def test_api_hat_crypto_layer_fuer_web_push(template):
    template.has_resource_properties(
        "AWS::Lambda::LayerVersion", {"CompatibleArchitectures": ["arm64"], "CompatibleRuntimes": ["python3.12"]}
    )


def test_alte_domain_leitet_um(template):
    template.has_resource_properties(
        "AWS::CloudFront::Distribution", {"DistributionConfig": Match.object_like({"Aliases": [DOMAIN, OLD_DOMAIN]})}
    )
    code = next(iter(template.find_resources("AWS::CloudFront::Function").values()))["Properties"]["FunctionCode"]
    assert OLD_DOMAIN in code and f"https://{DOMAIN}" in code and "301" in code


def test_api_darf_fehlerzahlen_lesen(template):
    template.has_resource_properties(
        "AWS::Lambda::Function",
        {"Handler": "api.handler", "Environment": {"Variables": {"MONITOR_FUNCTIONS": Match.any_value()}}},
    )
    template.has_resource_properties(
        "AWS::IAM::Policy",
        {
            "PolicyDocument": Match.object_like(
                {"Statement": Match.array_with([Match.object_like({"Action": "cloudwatch:GetMetricData"})])}
            )
        },
    )


def test_empfehlungen_jede_nacht(template):
    template.has_resource_properties("AWS::Events::Rule", {"ScheduleExpression": "cron(0 2 * * ? *)"})
    template.has_resource_properties("AWS::Lambda::Function", {"Handler": "empfehlungen.nightly", "Timeout": 900})
    template.has_resource_properties("AWS::Events::Rule", {"ScheduleExpression": "cron(0 9 31 12 ? *)"})
    template.has_resource_properties("AWS::Lambda::Function", {"Handler": "push.new_year"})


def test_neuerscheinungen_morgens_um_neun(template):
    template.has_resource_properties(
        "AWS::Scheduler::Schedule",
        {"ScheduleExpression": "cron(0 9 * * ? *)", "ScheduleExpressionTimezone": "Europe/Berlin"},
    )
    template.has_resource_properties("AWS::Lambda::Function", {"Handler": "push.releases"})
