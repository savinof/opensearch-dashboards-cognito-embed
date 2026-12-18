# Embed OpenSearch Dashboards in your website with Cognito authentication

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


In this blog post, we'll explore how to embed an authenticated OpenSearch Dashboards domain into a website using [Amazon Cognito](https://aws.amazon.com/cognito/) for user authentication. We'll extend the [CloudFront Authorization@Edge](https://aws.amazon.com/blogs/networking-and-content-delivery/authorizationedge-using-cookies-protect-your-amazon-cloudfront-content-from-being-downloaded-by-unauthenticated-users/) solution with additional behavior to handle the integration with OpenSearch Dashboards, and leverage [Amazon CloudFront](https://aws.amazon.com/cloudfront/) to serve content to the authenticated user.

[Amazon OpenSearch Service](https://aws.amazon.com/opensearch-service/) is a fully managed service for deploying, operating, and scaling OpenSearch clusters in a simple and cost-effective manner. [OpenSearch](https://opensearch.org/) is an open-source distributed search and analytics engine widely used for searching, analyzing, and visualizing data. [OpenSearch Dashboards](https://opensearch.org/docs/latest/dashboards/) is the web interface that allows you to create and manage dashboards, visualizations, and reports based on your data stored in OpenSearch.

Embedding an authenticated OpenSearch Dashboards domain into a website using Cognito presents a significant challenge: the need for users to perform a separate login process for accessing the embedded OpenSearch Dashboards, even after being authenticated on the parent website. Forcing users to undergo separate login processes for the parent website and the embedded OpenSearch Dashboards component can significantly degrade the overall user experience. The Cognito access tokens issued for the parent website are typically scoped to that domain and may not be automatically recognized by the OpenSearch Dashboards domain, even when embedded within the same application. As a result, users would need to authenticate again specifically for the OpenSearch Dashboards, creating an unnecessary extra step in their workflow.

This solution aims to address this double login issue by leveraging Amazon CloudFront, AWS Lambda@Edge, and Amazon Cognito in a way that enables seamless authentication for both the parent website and the embedded OpenSearch Dashboards domain. While maintaining essential security measures like Content Security Policies (CSP) and X-Frame-Options headers, this approach ensures a cohesive and unified authentication experience for users, eliminating the need for separate login processes.

## Solution overview

![CloudFront routes site requests to S3 and dashboard requests through an ALB and private Nginx proxy to OpenSearch](doc/architecture.svg)

The page and its iframe share one CloudFront hostname. Lambda@Edge checks
session cookies before CloudFront routes each protected request.

- **Website** — CloudFront reads static assets from a private S3 bucket using origin access control.
- **Dashboards** — CloudFront disables caching for `/_dashboards/*` and uses the Route 53 origin alias to reach the public Application Load Balancer. Its security group limits traffic to the CloudFront prefix list. The listener checks the origin header and path.
- **Private network** — Nginx strips the origin header and verifies the OpenSearch TLS certificate. OpenSearch applies the viewer's index and tenant permissions. The sample uses a single proxy instance.

Follow **1–2** for the session check. The website loads from S3 through origin access control (OAC) at **3**. The iframe follows **4–6** through the load balancer and NGINX to OpenSearch. Route 53 and Certificate Manager configure the origin hostname and TLS.

[Edit the diagram in draw.io](doc/architecture.drawio) · [Origin access guide](doc/origin-security.md) · [Icon credits](doc/diagram-notes.md)

## Key solution parameters and behavior

The core component of this solution is built upon Cloudfront Authorization@Edge repository, with the addition of OpenSearch Dashboards behavior. Several key parameters play a crucial role in enabling this integration:

1. **HttpHeaders**: This parameter specifies a set of HTTP headers that enable the correct functioning and embedding of OpenSearch Dashboards within the website.
2. **CookieCompatibility**: By setting this parameter to `"elasticsearch"`, the solution ensures that cookies are set with the required keys (`ID-TOKEN`, `ACCESS-TOKEN`, `REFRESH-TOKEN`) to allow OpenSearch Dashboards to recognize and validate the user's authentication state.
3. **EnableSPAMode**: In this implementation, `EnableSPAMode` is set to `false`, which utilizes the static site mode. In this mode, a client secret is used for the Cognito User Pool client, and cookies are set with the `HttpOnly` attribute, ensuring that they can only be accessed via HTTP(S) requests and not through client-side scripts.

While the current configuration uses the static site mode, the solution can be adapted to work with the Single-Page Application (SPA) mode as well. In the SPA mode, cookies are not set with the `HttpOnly` attribute, allowing client-side scripts to access them. To enable SPA mode, you would need to:

* Set the `EnableSPAMode` parameter to `true`.
* Consider passing the appropriate `CookieSettings` parameter to configure the desired cookie behavior.
* Update the CloudFormation template to include a CloudFront error page that redirects to the `index.html` file, ensuring proper routing for single-page applications. 
    

Additionally, the `RewritePathWithTrailingSlashToIndex` parameter is set to `true`, which ensures that requests with a trailing slash are rewritten to serve the `index.html` file. This behavior may need to be disabled (`false`) when working with single-page applications, depending on the specific routing requirements.

## Sign-in and dashboard requests

```mermaid
sequenceDiagram
    participant B as Browser
    participant E as CloudFront + Lambda@Edge
    participant C as Cognito
    participant S as S3
    participant P as ALB + Nginx
    participant O as OpenSearch
    B->>E: GET /
    opt Sign-in required
        E-->>B: Redirect to Cognito
        B->>C: Sign in
        C-->>B: Redirect with authorization code
        B->>E: GET /parseauth with code and state
        E->>C: Exchange code for tokens
        C-->>E: ID, access and refresh tokens
        E-->>B: Set cookies and redirect
        B->>E: Retry with session cookies
    end
    E->>S: Read index.html on cache miss
    S-->>E: Static page
    E-->>B: HTML with same-origin iframe
    B->>E: GET /_dashboards/app/home
    E->>E: Validate session
    E->>P: Forward cookies and origin header
    P->>O: Forward request without origin header
    O-->>P: Response subject to viewer permissions
    P-->>E: Dashboard response
    E->>E: Filter token cookies on origin response
    E-->>B: Render iframe
```

The diagram follows a successful login. Cognito issues the tokens. The edge
callback sets session cookies, and the dashboard response handler prevents
OpenSearch from overwriting those token cookies. The `/refreshauth` and
`/signout` routes use separate Lambda@Edge handlers.

To configure granular permissions and roles for OpenSearch clusters based on Cognito authentication, please refer to [Configuring Amazon Cognito authentication for OpenSearch Dashboards](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/cognito-auth.html).



## Deployment

Follow the [sandbox deployment guide](README.md#deploy-a-sandbox-in-us-east-1)
for the current network parameters, access mappings and verification steps.
The sample iframe uses the relative URL `/_dashboards/app/home#/`.

## Cleanup

To avoid incurring unnecessary charges, it's important to delete the resources created during the deployment procedure when they are no longer needed. Follow these steps to clean up the resources:


1. **Delete the website content from the S3 bucket**
    Delete all the files in the `WebsiteContentBucket` S3 bucket. By ensuring the bucket is empty, CloudFormation will be able to delete the bucket itself during the stack deletion process.
2. **Delete the CloudFormation stack**
    Run the following command to delete the CloudFormation stack:

```
   sam delete --stack-name "embed-opensearch-dashboards-cognito"
```

Note: During the stack deletion process, some of the Lambda@Edge functions may end up in a `DELETE_FAILED` state. If this occurs, wait a few hours and re-run the same command again. This will allow CloudFormation to retry the deletion and successfully remove all the resources.

By following these steps, you'll ensure that all the resources created during the deployment procedure are properly deleted, preventing any unnecessary charges from accruing on your AWS account.

## Conclusion

Throughout this blog post, we explored a solution for embedding an authenticated OpenSearch Dashboards domain into a website using Amazon Cognito for user authentication. By extending the Cloudfront Authorization@Edge solution with additional behavior and leveraging services like Amazon CloudFront, AWS Lambda, and Amazon S3, we were able to provide a seamless and secure experience for users.

The proposed solution tackles the challenge of double logins when embedding authenticated OpenSearch Dashboards into a website. By seamlessly integrating Amazon Cognito authentication with CloudFront and Lambda@Edge, users can access the OpenSearch Dashboards content without the need for a separate authentication process, providing a cohesive and unified experience. The solution ensures that access tokens issued by Cognito for the parent website are automatically recognized and honored by the embedded OpenSearch Dashboards domain, eliminating the need for users to perform multiple logins.

While the implementation details might seem complex at first glance, the step-by-step instructions provided in this post should guide you through the deployment process, enabling you to integrate OpenSearch Dashboards into your website or application with relative ease.

Notably, the Cloudfront Authorization@Edge solution played a crucial role in simplifying the implementation and enabling the reuse of existing code. By leveraging this solution, you’ll be able to implement the desired mechanism efficiently and effectively.

We hope this blog post has provided you with valuable insights and a practical solution for integrating OpenSearch Dashboards into your website using Cognito authentication. Feel free to share your experiences, feedback, or any improvements you've made to the solution in the comments section below.