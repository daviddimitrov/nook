import os

import aws_cdk as cdk

from stacks.nook_stack import NookStack

app = cdk.App()
NookStack(
    app,
    "Nook",
    env=cdk.Environment(account=os.environ.get("CDK_DEFAULT_ACCOUNT"), region="eu-central-1"),
)
cdk.Tags.of(app).add("project", "nook")
app.synth()
