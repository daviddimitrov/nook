"""Nook: Tabelle, Cognito (Registrieren nur per Einladungslink), API und Web-App unter purl.daviddimitrov.de."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import jsii
from aws_cdk import BundlingOptions, CfnOutput, Duration, ILocalBundling, RemovalPolicy, Stack, TimeZone
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_authorizers as authorizers
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_certificatemanager as acm
from aws_cdk import aws_cloudfront as cf
from aws_cdk import aws_cloudfront_origins as origins
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_dynamodb as ddb
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_route53 as route53
from aws_cdk import aws_route53_targets as r53targets
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_s3_deployment as s3deploy
from aws_cdk import aws_scheduler as scheduler
from aws_cdk import aws_scheduler_targets as scheduler_targets
from aws_cdk import custom_resources as cr
from constructs import Construct

ROOT = Path(__file__).resolve().parents[2]


@jsii.implements(ILocalBundling)
class CryptoBundling:
    """cryptography für Web Push: Wheels für ARM64 lokal per pip holen, ohne Docker."""

    def try_bundle(self, output_dir: str, *_args, **_kwargs) -> bool:
        subprocess.run(  # noqa: S603 - feste Argumente
            [
                sys.executable, "-m", "pip", "install", "-q", "-r", str(ROOT / "infra" / "layer" / "requirements.txt"),
                "--platform", "manylinux2014_aarch64", "--only-binary=:all:", "--python-version", "3.12",
                "--implementation", "cp", "-t", f"{output_dir}/python",
            ],
            check=True,
        )  # fmt: skip
        return True


ZONE_NAME = "daviddimitrov.de"
DOMAIN = f"purl.{ZONE_NAME}"
# Alter Name der App: leitet dauerhaft auf DOMAIN weiter
OLD_DOMAIN = f"nook.{ZONE_NAME}"
# Quarto im selben Konto: Bücher einmalig umziehen (nur lesen), Höhenvergleich vom KI-Assistenten
QUARTO_TABLE = "quarto"

# CloudFront-Funktion: nook.… leitet mit Pfad und Query dauerhaft auf purl.… um
OLD_DOMAIN_REDIRECT = f"""function handler(event) {{
  var r = event.request;
  if (r.headers.host.value !== "{OLD_DOMAIN}") return r;
  var q = Object.keys(r.querystring).map(function (k) {{
    var v = r.querystring[k];
    return v.multiValue ? v.multiValue.map(function (m) {{ return k + "=" + m.value; }}).join("&") : k + "=" + v.value;
  }}).join("&");
  var url = "https://{DOMAIN}" + r.uri + (q ? "?" + q : "");
  return {{ statusCode: 301, statusDescription: "Moved Permanently", headers: {{ location: {{ value: url }} }} }};
}}"""

# Wie Quarto: nur eigene Skripte, Cover von Google Books und Open Library, Login direkt bei Cognito
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob: https://books.google.com https://covers.openlibrary.org https://*.archive.org",
        "font-src 'self' data:",
        "connect-src 'self' https://cognito-idp.eu-central-1.amazonaws.com https://books.google.com"
        " https://covers.openlibrary.org https://*.archive.org",
        "worker-src 'self' blob:",
        "manifest-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)


class NookStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        table = ddb.TableV2(
            self,
            "Table",
            partition_key=ddb.Attribute(name="PK", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="SK", type=ddb.AttributeType.STRING),
            billing=ddb.Billing.on_demand(),
            time_to_live_attribute="expires",  # geteilte Bücher (Blasen) nach 14 Tagen
            point_in_time_recovery_specification=ddb.PointInTimeRecoverySpecification(
                point_in_time_recovery_enabled=True
            ),
            deletion_protection=True,
            removal_policy=RemovalPolicy.RETAIN,
        )

        def function(
            name: str, handler: str, env: dict[str, str], timeout: int = 10, layers: list | None = None
        ) -> lambda_.Function:
            return lambda_.Function(
                self,
                name,
                runtime=lambda_.Runtime.PYTHON_3_12,
                architecture=lambda_.Architecture.ARM_64,
                handler=handler,
                code=lambda_.Code.from_asset(str(ROOT / "backend" / "src"), exclude=["**/__pycache__", "*.egg-info"]),
                memory_size=256,
                timeout=Duration.seconds(timeout),
                environment=env,
                layers=layers,
                log_group=logs.LogGroup(
                    self, f"{name}Logs", retention=logs.RetentionDays.ONE_MONTH, removal_policy=RemovalPolicy.DESTROY
                ),
            )

        # Startlink fürs erste Konto (GitHub-Secret NOOK_START_INVITE), danach laden Mitglieder per eigenem Link ein
        start_invite = {"NOOK_START_INVITE": os.environ.get("NOOK_START_INVITE", "")}
        signup_fn = function("SignupFn", "signup.handler", {"TABLE_NAME": table.table_name, **start_invite})
        table.grant_read_write_data(signup_fn)  # schreibt SIGNUP-Merker für die Freigabe

        # Registrieren nur mit Einladungslink (signup.py prüft den Code), kein MFA, Konto sofort aktiv
        pool = cognito.UserPool(
            self,
            "Users",
            self_sign_up_enabled=True,
            sign_in_aliases=cognito.SignInAliases(username=True, email=True),
            sign_in_case_sensitive=False,
            standard_attributes=cognito.StandardAttributes(email=cognito.StandardAttribute(required=True)),
            mfa=cognito.Mfa.OFF,
            password_policy=cognito.PasswordPolicy(
                min_length=10,
                require_lowercase=True,
                require_digits=True,
                require_uppercase=False,
                require_symbols=False,
            ),
            account_recovery=cognito.AccountRecovery.EMAIL_ONLY,
            lambda_triggers=cognito.UserPoolTriggers(pre_sign_up=signup_fn),
            removal_policy=RemovalPolicy.RETAIN,
        )
        client = pool.add_client(
            "Web",
            auth_flows=cognito.AuthFlow(user_password=True),
            generate_secret=False,
            prevent_user_existence_errors=True,
            enable_token_revocation=True,
            access_token_validity=Duration.hours(1),
            id_token_validity=Duration.hours(1),
            refresh_token_validity=Duration.days(365),
        )

        crypto_layer = lambda_.LayerVersion(
            self,
            "CryptoLayer",
            compatible_runtimes=[lambda_.Runtime.PYTHON_3_12],
            compatible_architectures=[lambda_.Architecture.ARM_64],
            code=lambda_.Code.from_asset(
                str(ROOT / "infra" / "layer"),
                bundling=BundlingOptions(
                    image=lambda_.Runtime.PYTHON_3_12.bundling_image,
                    command=["bash", "-c", "pip install -r requirements.txt -t /asset-output/python"],
                    local=CryptoBundling(),
                ),
            ),
        )
        api_fn = function(
            "ApiFn",
            "api.handler",
            {
                "TABLE_NAME": table.table_name,
                "QUARTO_TABLE": QUARTO_TABLE,
                "GOOGLE_BOOKS_KEY": os.environ.get("GOOGLE_BOOKS_KEY", ""),
                # "nookname=quartoname", mehrere mit Komma: einmaliger Bücher-Umzug aus Quarto
                "NOOK_IMPORT": os.environ.get("NOOK_IMPORT", ""),
                # Konto löschen: Passwort prüfen und Cognito-Konto mit dessen eigenem Token löschen
                "CLIENT_ID": client.user_pool_client_id,
                # Freigabe ablehnen löscht das Cognito-Konto
                "USER_POOL_ID": pool.user_pool_id,
                **start_invite,
            },
            timeout=29,  # Nachschlagen von Covern, Genres, Seiten kann dauern; das HTTP API bricht nach 30 s ab
            layers=[crypto_layer],
        )
        table.grant_read_write_data(api_fn)
        api_fn.add_to_role_policy(
            iam.PolicyStatement(actions=["cognito-idp:AdminDeleteUser"], resources=[pool.user_pool_arn])
        )
        ddb.Table.from_table_name(self, "QuartoTable", QUARTO_TABLE).grant_read_data(api_fn)
        # Genre-Einordnung und Empfehlungen mit Claude Haiku (EU-Profil verteilt auf EU-Regionen)
        haiku = iam.PolicyStatement(
            actions=["bedrock:InvokeModel"],
            resources=[
                "arn:aws:bedrock:*::foundation-model/anthropic.claude-haiku-*",
                f"arn:aws:bedrock:{self.region}:{self.account}:inference-profile/eu.anthropic.claude-haiku-*",
            ],
        )
        api_fn.add_to_role_policy(haiku)
        # Leseberater für Empfehlungen: Claude Sonnet, ein Aufruf je Person und Lauf
        sonnet = iam.PolicyStatement(
            actions=["bedrock:InvokeModel"],
            resources=[
                "arn:aws:bedrock:*::foundation-model/anthropic.claude-sonnet-*",
                f"arn:aws:bedrock:{self.region}:{self.account}:inference-profile/eu.anthropic.claude-sonnet-*",
            ],
        )

        # Empfehlungen: jede Nacht um 3 Uhr (MEZ), älteste Liste zuerst.
        # Fällig: keine Liste, altes Verfahren oder 30 Tage alt (Davids Entscheidung 21.12.)
        recs_fn = function(
            "RecsFn",
            "empfehlungen.nightly",
            {"TABLE_NAME": table.table_name, "GOOGLE_BOOKS_KEY": os.environ.get("GOOGLE_BOOKS_KEY", "")},
            timeout=900,
        )
        table.grant_read_write_data(recs_fn)
        recs_fn.add_to_role_policy(haiku)
        recs_fn.add_to_role_policy(sonnet)
        # Nachtlauf startet je Person einen eigenen Lauf derselben Lambda (Name erst beim Deploy bekannt: Muster)
        recs_fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=["lambda:InvokeFunction"],
                resources=[f"arn:aws:lambda:{self.region}:{self.account}:function:*RecsFn*"],
            )
        )
        events.Rule(
            self,
            "RecsNightly",
            schedule=events.Schedule.cron(minute="0", hour="2"),
            targets=[targets.LambdaFunction(recs_fn, retry_attempts=0)],
        )
        # 31. Dezember, 10 Uhr MEZ: Mitteilung „Jahresrückblick ist da“
        new_year_fn = function(
            "NewYearFn", "push.new_year", {"TABLE_NAME": table.table_name}, timeout=300, layers=[crypto_layer]
        )
        table.grant_read_write_data(new_year_fn)
        events.Rule(
            self,
            "NewYear",
            schedule=events.Schedule.cron(minute="0", hour="9", day="31", month="12"),
            targets=[targets.LambdaFunction(new_year_fn, retry_attempts=0)],
        )
        # Jeden Morgen um 9 (Ortszeit, auch im Sommer): Neuerscheinungen aus der Merkliste melden
        releases_fn = function(
            "ReleasesFn",
            "push.releases",
            {"TABLE_NAME": table.table_name, "GOOGLE_BOOKS_KEY": os.environ.get("GOOGLE_BOOKS_KEY", "")},
            timeout=900,
            layers=[crypto_layer],
        )
        table.grant_read_write_data(releases_fn)
        scheduler.Schedule(
            self,
            "Releases",
            schedule=scheduler.ScheduleExpression.cron(minute="0", hour="9", time_zone=TimeZone.of("Europe/Berlin")),
            target=scheduler_targets.LambdaInvoke(releases_fn, retry_attempts=0),
        )
        # Einmal beim Deploy (21.12.): Testkonto „yes“ aufräumen, abgelehnt vor dem GONE-Fix (Davids Test)
        cr.AwsCustomResource(
            self,
            "PurgeYes20261221",
            on_create=cr.AwsSdkCall(
                service="Lambda",
                action="invoke",
                parameters={
                    "FunctionName": api_fn.function_name,
                    "InvocationType": "Event",
                    "Payload": '{"purge": "yes"}',
                },
                physical_resource_id=cr.PhysicalResourceId.of("purge-yes-20261221"),
            ),
            policy=cr.AwsCustomResourcePolicy.from_statements(
                [iam.PolicyStatement(actions=["lambda:InvokeFunction"], resources=[api_fn.function_arn])]
            ),
            install_latest_aws_sdk=False,
        )
        # Einmal beim Deploy (26.12., David): Judiths Liste neu, dazu Klappentexte in fertigen Listen ersetzen.
        # Getrennte Läufe: zusammen kam ihre Liste nicht dran. Für einen neuen Lauf die ID ändern.
        invoke_recs = cr.AwsCustomResourcePolicy.from_statements(
            [iam.PolicyStatement(actions=["lambda:InvokeFunction"], resources=[recs_fn.function_arn])]
        )
        for name, payload in (("RecsJudith20261226b", '{"name": "judith"}'), ("RecsTexte20261226b", '{"texte": 1}')):
            cr.AwsCustomResource(
                self,
                name,
                on_create=cr.AwsSdkCall(
                    service="Lambda",
                    action="invoke",
                    parameters={
                        "FunctionName": recs_fn.function_name,
                        "InvocationType": "Event",
                        "Payload": payload,
                    },
                    physical_resource_id=cr.PhysicalResourceId.of(name),
                ),
                policy=invoke_recs,
                install_latest_aws_sdk=False,
            )
        # Bei jedem Deploy: Läufe seit gestern mit Zahl der Bücher oder Fehler, ohne Namen (das Log ist öffentlich).
        run_id = os.environ.get("GITHUB_RUN_ID", "lokal")
        stand = cr.AwsCustomResource(
            self,
            "RecsStand",
            on_update=cr.AwsSdkCall(
                service="Lambda",
                action="invoke",
                parameters={"FunctionName": recs_fn.function_name, "Payload": '{"stand": 1}'},
                physical_resource_id=cr.PhysicalResourceId.of(f"recs-stand-{run_id}"),
                output_paths=["Payload"],
            ),
            policy=invoke_recs,
            install_latest_aws_sdk=False,
        )
        CfnOutput(self, "RecsStandOutput", value=stand.get_response_field("Payload"))

        # Einmal beim Deploy (28.12., David): Erscheinungstermine für alle Merklisten, Ergebnis als Zahlen im Log
        termine = cr.AwsCustomResource(
            self,
            "Termine20261228b",
            on_create=cr.AwsSdkCall(
                service="Lambda",
                action="invoke",
                parameters={"FunctionName": recs_fn.function_name, "Payload": '{"termine": 1}'},
                physical_resource_id=cr.PhysicalResourceId.of("termine-20261228b"),
                output_paths=["Payload"],
            ),
            policy=invoke_recs,
            install_latest_aws_sdk=False,
        )
        CfnOutput(self, "TermineOutput", value=termine.get_response_field("Payload"))

        # Einmal beim Deploy (21.12.): Open-Library-Werke aller Bücher (gemeinsam gelesen bei Übersetzungen)
        cr.AwsCustomResource(
            self,
            "Works20261221",
            on_create=cr.AwsSdkCall(
                service="Lambda",
                action="invoke",
                parameters={
                    "FunctionName": recs_fn.function_name,
                    "InvocationType": "Event",
                    "Payload": '{"werke": 1}',
                },
                physical_resource_id=cr.PhysicalResourceId.of("works-20261221"),
            ),
            policy=cr.AwsCustomResourcePolicy.from_statements(
                [iam.PolicyStatement(actions=["lambda:InvokeFunction"], resources=[recs_fn.function_arn])]
            ),
            install_latest_aws_sdk=False,
        )

        session_fn = function(
            "SessionFn", "session.handler", {"CLIENT_ID": client.user_pool_client_id, "APP_ORIGIN": f"https://{DOMAIN}"}
        )

        # Monitoring (nur Admin): Abstürze und Zeitlimits der Lambdas. GetMetricData kennt keine Rechte je Ressource.
        api_fn.add_environment("MONITOR_FUNCTIONS", f"{recs_fn.function_name},{session_fn.function_name}")
        api_fn.add_to_role_policy(iam.PolicyStatement(actions=["cloudwatch:GetMetricData"], resources=["*"]))

        http_api = apigw.HttpApi(self, "HttpApi", create_default_stage=True)
        api_integration = integrations.HttpLambdaIntegration("ApiIntegration", api_fn)
        http_api.add_routes(
            path="/api/{proxy+}",
            methods=[apigw.HttpMethod.ANY],
            integration=api_integration,
            authorizer=authorizers.HttpJwtAuthorizer(
                "NookAuth",
                f"https://cognito-idp.{self.region}.amazonaws.com/{pool.user_pool_id}",
                jwt_audience=[client.user_pool_client_id],
            ),
        )
        # Ohne Login: Einladungslink prüfen (Registrieren) und Refresh-Token-Cookie
        http_api.add_routes(path="/api/invite/{code}", methods=[apigw.HttpMethod.GET], integration=api_integration)
        http_api.add_routes(
            path="/api/auth/{proxy+}",
            methods=[apigw.HttpMethod.POST],
            integration=integrations.HttpLambdaIntegration("SessionIntegration", session_fn),
        )
        stage = http_api.default_stage.node.default_child
        stage.default_route_settings = apigw.CfnStage.RouteSettingsProperty(
            throttling_rate_limit=20, throttling_burst_limit=50
        )

        # ---------- Web-App ----------
        zone_id = os.environ.get("HOSTED_ZONE_ID")
        zone = (
            route53.HostedZone.from_hosted_zone_attributes(self, "Zone", hosted_zone_id=zone_id, zone_name=ZONE_NAME)
            if zone_id
            else route53.HostedZone.from_lookup(self, "Zone", domain_name=ZONE_NAME)
        )
        certificate = acm.DnsValidatedCertificate(
            self,
            "Certificate",
            domain_name=DOMAIN,
            subject_alternative_names=[OLD_DOMAIN],
            hosted_zone=zone,
            region="us-east-1",
        )
        site_bucket = s3.Bucket(
            self,
            "SiteBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )
        security_headers = cf.ResponseHeadersPolicy(
            self,
            "SecurityHeaders",
            security_headers_behavior=cf.ResponseSecurityHeadersBehavior(
                content_security_policy=cf.ResponseHeadersContentSecurityPolicy(
                    content_security_policy=CONTENT_SECURITY_POLICY, override=True
                ),
                content_type_options=cf.ResponseHeadersContentTypeOptions(override=True),
                frame_options=cf.ResponseHeadersFrameOptions(frame_option=cf.HeadersFrameOption.DENY, override=True),
                referrer_policy=cf.ResponseHeadersReferrerPolicy(
                    referrer_policy=cf.HeadersReferrerPolicy.STRICT_ORIGIN_WHEN_CROSS_ORIGIN, override=True
                ),
                strict_transport_security=cf.ResponseHeadersStrictTransportSecurity(
                    access_control_max_age=Duration.days(365), include_subdomains=False, override=True
                ),
            ),
        )
        distribution = cf.Distribution(
            self,
            "Distribution",
            domain_names=[DOMAIN, OLD_DOMAIN],
            certificate=certificate,
            default_root_object="index.html",
            default_behavior=cf.BehaviorOptions(
                origin=origins.S3BucketOrigin.with_origin_access_control(site_bucket),
                viewer_protocol_policy=cf.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                response_headers_policy=security_headers,
                function_associations=[
                    cf.FunctionAssociation(
                        event_type=cf.FunctionEventType.VIEWER_REQUEST,
                        function=cf.Function(
                            self,
                            "OldDomainRedirect",
                            runtime=cf.FunctionRuntime.JS_2_0,
                            code=cf.FunctionCode.from_inline(OLD_DOMAIN_REDIRECT),
                        ),
                    )
                ],
            ),
        )
        # Authorization muss im Cache-Key stehen, sonst leitet CloudFront ihn nicht weiter. TTL 0.
        api_cache = cf.CachePolicy(
            self,
            "ApiCache",
            default_ttl=Duration.seconds(0),
            min_ttl=Duration.seconds(0),
            max_ttl=Duration.seconds(1),
            header_behavior=cf.CacheHeaderBehavior.allow_list("Authorization"),
            query_string_behavior=cf.CacheQueryStringBehavior.all(),
        )
        distribution.add_behavior(
            "/api/*",
            origin=origins.HttpOrigin(f"{http_api.api_id}.execute-api.{self.region}.amazonaws.com"),
            allowed_methods=cf.AllowedMethods.ALLOW_ALL,
            cache_policy=api_cache,
            origin_request_policy=cf.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
            viewer_protocol_policy=cf.ViewerProtocolPolicy.HTTPS_ONLY,
        )
        # DNB-Cover über die eigene Domain: Browser bekommen bei der DNB eine Bot-Prüfung statt des Bildes,
        # CloudFront fragt ohne Browser-Kennung an (22.12.)
        distribution.add_behavior(
            "/opac/mvb/cover*",
            origin=origins.HttpOrigin("portal.dnb.de"),
            cache_policy=cf.CachePolicy(
                self,
                "DnbCoverCache",
                default_ttl=Duration.days(30),
                min_ttl=Duration.days(1),
                max_ttl=Duration.days(365),
                query_string_behavior=cf.CacheQueryStringBehavior.allow_list("isbn", "size"),
            ),
            viewer_protocol_policy=cf.ViewerProtocolPolicy.HTTPS_ONLY,
        )
        target = route53.RecordTarget.from_alias(r53targets.CloudFrontTarget(distribution))
        # Logische IDs der alten Einträge bleiben, damit nook.… beim Umstellen nicht kurz verschwindet
        route53.ARecord(self, "AliasA", zone=zone, record_name=OLD_DOMAIN, target=target)
        route53.AaaaRecord(self, "AliasAaaa", zone=zone, record_name=OLD_DOMAIN, target=target)
        route53.ARecord(self, "PurlA", zone=zone, record_name=DOMAIN, target=target)
        route53.AaaaRecord(self, "PurlAaaa", zone=zone, record_name=DOMAIN, target=target)

        dist = ROOT / "web" / "dist"
        site = (
            s3deploy.Source.asset(str(dist))
            if dist.exists()
            else s3deploy.Source.data("index.html", "Frontend wurde nicht gebaut: npm run build in web/")
        )
        s3deploy.BucketDeployment(
            self,
            "DeploySite",
            destination_bucket=site_bucket,
            sources=[
                site,
                s3deploy.Source.json_data(
                    "config.json", {"region": self.region, "userPoolClientId": client.user_pool_client_id}
                ),
            ],
            distribution=distribution,
            distribution_paths=["/*"],
        )

        CfnOutput(self, "SiteUrl", value=f"https://{DOMAIN}")
        CfnOutput(self, "TableName", value=table.table_name)
