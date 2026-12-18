# CloudFront and origin access

The default cloudfront.net address uses the CloudFront default certificate.
CloudFront controls its TLS policy. For a TLS 1.2 minimum, supply both
`ViewerDomainName` and `ViewerCertificateArn` in the SAM parameter overrides.
Use a lowercase hostname without a trailing dot, distinct from OriginDomain,
and an issued us-east-1 ACM certificate covering that hostname. Create a DNS
alias to the distribution after deployment. Use the ViewerUrl output for login.
Only the selected hostname is registered for Cognito callbacks and logout.
CertificateARN continues to secure the ALB origin.

## Who can read the origin header

The prefix list limits connections to CloudFront infrastructure shared across
customers. The random header further restricts requests. Treat read access to
the ALB rule and distribution configuration as secret access. Secrets Manager
protects the source value but both services receive a copy.

- Review effective permissions including broad read-only roles. Restrict
  elasticloadbalancing:DescribeRules, cloudfront:GetDistribution,
  cloudfront:GetDistributionConfig and secretsmanager:GetSecretValue to
  trusted operators and deployment roles. Include any configuration archives.
- Do not log the header or paste rule values in tickets. Keep OpenSearch
  authorization enforced independently. Check direct origin denial and
  authenticated dashboard access after every change.

## Rotate with a staged stack update

Changing the secret value alone does not refresh CloudFormation references.
First add a second generated secret with a new logical ID and allow both
references in the ALB rule. After that update completes, change the distribution
header reference to the new secret. Wait for distribution deployment and
verify dashboard queries before removing the old rule value and secret.
If verification fails, restore the previous distribution reference while
both values are still accepted. Limit the overlap if exposure is suspected.
