# Security

If you discover a potential security issue in this project, we ask that you notify AWS Security via our [vulnerability reporting page](https://aws.amazon.com/security/vulnerability-reporting/). Please do **not** create a public GitHub issue.

## Reporting Security Issues

**Please do not report security vulnerabilities through public GitHub issues.**

Instead, please report them to the AWS Security team. You can do this by:

1. Visiting the [AWS Vulnerability Reporting page](https://aws.amazon.com/security/vulnerability-reporting/)
2. Following the instructions to submit your report

Please include the following information in your report (as much as you can provide):

* Type of issue (e.g., buffer overflow, SQL injection, cross-site scripting, etc.)
* Full paths of source file(s) related to the manifestation of the issue
* The location of the affected source code (tag/branch/commit or direct URL)
* Any special configuration required to reproduce the issue
* Step-by-step instructions to reproduce the issue
* Proof-of-concept or exploit code (if possible)
* Impact of the issue, including how an attacker might exploit the issue

This information will help us triage your report more quickly.

## Security Best Practices

When using this sample code:

1. **Never commit credentials** - Use AWS Secrets Manager or Systems Manager Parameter Store for sensitive values
2. **Review IAM permissions** - Follow the principle of least privilege for all IAM roles (CodeBuild, CodePipeline, EventBridge)
3. **Enable logging** - Keep S3 access logging and CloudFront standard logging enabled, and retain CodeBuild logs in CloudWatch
4. **Use HTTPS** - Always use HTTPS for production deployments
5. **Restrict bucket access** - Keep S3 public access blocked and serve content only through CloudFront with Origin Access Control (OAC)
6. **Monitor pipelines** - Set up CloudWatch alarms and notifications for pipeline and build failures
7. **Keep dependencies updated** - Regularly update npm packages, Python dependencies, and CDK versions
8. **Review content security headers** - Keep the CloudFront response headers policy (CSP, HSTS, frame options) aligned with your application's needs
9. **Enable encryption** - Use encryption at rest (KMS) and in transit (TLS) for all data
10. **Review security scan results** - Act on findings from the ASH security scans that run in the pipeline test stage

## Use a Custom ACM Certificate for TLS Enforcement

The CDK code sets `minimum_protocol_version=TLS_V1_2_2021` on the CloudFront distribution. However, this setting only takes effect when a **custom ACM certificate** is attached. When using the default CloudFront domain (`*.cloudfront.net`), CloudFront forces a minimum of TLSv1 regardless of this configuration.

For production deployments, attach a custom domain with an AWS Certificate Manager (ACM) certificate to enforce TLS 1.2 as the minimum protocol version:

1. **Request or import a certificate** in ACM (must be in `us-east-1` for CloudFront):
   ```bash
   aws acm request-certificate \
     --domain-name app.example.com \
     --validation-method DNS \
     --region us-east-1
   ```

2. **Validate the certificate** by adding the DNS CNAME records that ACM provides.

3. **Update your CDK configuration** (`config/dev.json` or equivalent) to supply the certificate ARN and custom domain:
   ```json
   {
     "cloudfront": {
       "certificate_arn": "arn:aws:acm:us-east-1:account_no:certificate/abc-123",
       "domain_names": ["app.example.com"],
       "minimum_protocol_version": "TLSv1.2_2021"
     }
   }
   ```

4. **Create a DNS alias** (Route 53 or your DNS provider) pointing `app.example.com` to the CloudFront distribution domain name.

Without a custom certificate, clients may negotiate connections using older TLS versions (TLSv1.0/1.1), which have known vulnerabilities. Attaching an ACM certificate ensures that the `TLS_V1_2_2021` security policy is enforced at the edge, rejecting connections that do not support TLS 1.2 or later.

## Preferred Languages

We prefer all communications to be in English.
