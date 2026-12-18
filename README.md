# Embed OpenSearch Dashboards with Cognito Authentication

> **Access change.** Set `ADMIN_ROLE_ARN` to a dedicated IAM role you can assume
> from inside the VPC. Before updating an existing domain, verify admin access
> and review existing role mappings. After deployment, use that role to sign
> OpenSearch Security API requests (SigV4, service `es`). Add the
> `DashboardViewerRoleArn` output as a backend role for Dashboards access
> and a custom role limited to read/search on the intended indices and read
> access to the intended tenant. Preserve existing mappings. Check that the
> viewer has neither `all_access` nor `security_manager`. Until mapped,
> viewers may authenticate but cannot use the dashboard. Test with a separate
> viewer account and check that writes and security administration are denied.
> The stack no longer exports the app client secret. Review old exports and
> rotate previously exposed credentials if needed.


This project demonstrates how to embed an authenticated OpenSearch Dashboards domain into a website using Amazon Cognito for user authentication. It extends the CloudFront Authorization@Edge solution to handle integration with OpenSearch Dashboards and leverages Amazon CloudFront to serve content to authenticated users.

## Solution Overview

![CloudFront routes site requests to S3 and dashboard requests through an ALB and private Nginx proxy to OpenSearch](doc/architecture.svg)

The page and its iframe share one CloudFront hostname. Lambda@Edge checks
session cookies before CloudFront routes each protected request.

- **Website** — CloudFront reads static assets from a private S3 bucket using origin access control.
- **Dashboards** — CloudFront disables caching for `/_dashboards/*` and uses the Route 53 origin alias to reach the public Application Load Balancer. Its security group limits traffic to the CloudFront prefix list. The listener checks the origin header and path.
- **Private network** — Nginx strips the origin header and verifies the OpenSearch TLS certificate. OpenSearch applies the viewer's index and tenant permissions. The sample uses a single proxy instance.

Follow **1–2** for the session check. The website loads from S3 through origin access control (OAC) at **3**. The iframe follows **4–6** through the load balancer and NGINX to OpenSearch. Route 53 and Certificate Manager configure the origin hostname and TLS.

[Edit the diagram in draw.io](doc/architecture.drawio) · [Origin access guide](doc/origin-security.md) · [Icon credits](doc/diagram-notes.md)

[Follow the login and iframe sequence](blog.md#sign-in-and-dashboard-requests).

## Key Features

- Single sign-on experience for both the website and embedded OpenSearch Dashboards
- Secure authentication using Amazon Cognito
- Seamless integration of OpenSearch Dashboards within the website
- Customizable to work with both static sites and single-page applications (SPAs)

## Deploy a sandbox in us-east-1

Use a fresh stack. This example creates billable resources including an OpenSearch
domain, an ALB, a secret and an EC2 instance. Review the change set before approving.
Use Bash, AWS CLI v2, AWS SAM CLI, Python 3.12 and credentials for the sandbox.

```bash
git clone https://github.com/savinof/opensearch-dashboards-cognito-embed.git
cd opensearch-dashboards-cognito-embed
export AWS_DEFAULT_REGION=us-east-1
aws sts get-caller-identity
```

Set these shell variables before deploying.

| Variable | Required value |
|---|---|
| EMAIL | Inbox for the initial administrator-created Cognito viewer |
| ADMIN_ROLE_ARN | Dedicated existing IAM role described above |
| VPC | VPC ID with DNS resolution enabled |
| PRIVATE_A, PRIVATE_B | Private subnet IDs in different AZs. The proxy in A needs outbound package access via NAT or equivalent |
| PUBLIC_A, PUBLIC_B | Public subnet IDs in the same VPC, in different AZs, routed to an internet gateway |
| ZONE | Public Route 53 hosted zone ID without the hostedzone prefix |
| ORIGIN | Unused public hostname in that zone, without scheme or trailing dot |
| CERT | ARN of an issued ACM certificate covering ORIGIN in us-east-1 |

The ALB security group needs capacity for the CloudFront managed prefix list
(weight 55). Ensure the OpenSearch service-linked role exists and that the
deployment principal can read the public Amazon Linux AMI parameter and
resolve Secrets Manager references.

```bash
(
  set -eu
  prefix=$(aws ec2 describe-managed-prefix-lists \
    --filters Name=prefix-list-name,Values=com.amazonaws.global.cloudfront.origin-facing \
    --query 'PrefixLists[0].PrefixListId' --output text)
  [[ "$prefix" == pl-* ]] || exit 1
  sam validate --lint
  sam build
  sam deploy --confirm-changeset --parameter-overrides \
    EmailAddress="${EMAIL:?}" Nonce="$RANDOM" OpenSearchAdminRoleArn="${ADMIN_ROLE_ARN:?}" \
    VPCId="${VPC:?}" PrivateSubnet1="${PRIVATE_A:?}" PrivateSubnet2="${PRIVATE_B:?}" \
    PublicSubnet1="${PUBLIC_A:?}" PublicSubnet2="${PUBLIC_B:?}" \
    PublicZoneId="${ZONE:?}" OriginDomain="${ORIGIN:?}" CertificateARN="${CERT:?}" \
    CloudFrontPrefixList="$prefix"
)
```

Complete the role mapping above. Set BUCKET to the WebsiteContentBucket output.
The iframe uses the same CloudFront hostname as its parent.

```bash
aws s3 cp src/cfn-custom-resources/static-site/index.html "s3://${BUCKET:?}/index.html" \
  --cache-control 'max-age=60' --content-type 'text/html; charset=utf-8'
```

The default distribution URL is available as `DistributionDomainName`. The legacy
`DistributionDomaniName` output remains available for existing scripts. For custom
viewer TLS, DNS and header rotation, see the [origin guide](doc/origin-security.md).

### Verify before sharing

- Confirm the ALB target is healthy. A direct request to ORIGIN from the internet
  should be blocked. Only the distribution should reach the dashboard.
- Open the `ViewerUrl` output in a private
  browser window. Check login, a dashboard query and refresh. Check for 502s
  and redirects exposing internal endpoints.
- Repeat with a second identity and distinct tenant permissions. Confirm no
  cross-tenant results, then sign out via `/signout` and check session expiry.
- If the target stays unhealthy, inspect cloud-init logs via Session Manager
  and run `sudo nginx -t`. Instance creation alone does not confirm bootstrap.

## Cleanup

Remove the uploaded index from the sandbox bucket, then run
`sam delete --stack-name embed-opensearch-dashboards-cognito`.
Check for retained buckets, edge replicas and failed deletions.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- CloudFront Authorization@Edge solution

## Local checks

GitHub Actions runs these checks on pull requests and pushes to main.
Use Python 3.12 in a virtual environment. No AWS credentials are required.

```bash
python -m compileall -q src tests
python -m unittest discover -s tests -v
python -m pip install cfn-lint==1.64.0
cfn-lint template.yaml
```
