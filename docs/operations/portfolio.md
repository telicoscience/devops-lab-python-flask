# Reproduce the infrastructure lab without an AWS account

[Decision](../adr/0003-portfolio.md) · [Model](../../infra/terraform/) · [Reference workload](../ux/reference.md)

## Five-minute review

1. Use Terraform 1.10.5 and Bash. On Linux x86-64 the [CI job](../../.github/workflows/ci.yml) shows the pinned archive and SHA-256 verification. Installing the CLI requires a download. Validation runs locally.
2. From the repo root run `bash scripts/check-portfolio.sh`. Expect 4, 3, 2 and 1 passing cases across the workload module, scenario module, lab and comparison. Initialization uses only relative modules. No provider, credential, backend, remote state, saved plan or cloud account is needed.
3. In a scratch copy change the interval in the slower lab test from 300 to 600. Expect the existing 576 assertion to fail because the new result is 288. Restore the interval and rerun. An invalid profile is intentionally rejected by the workload validation tests.
4. For a visual demonstration use `python -m scripts.reference_lab` with the dev dependencies. Open http://127.0.0.1:5080/status and compare the process and storage timelines. Stop with Ctrl+C. The synthetic outage exists only in the local process.

## Architecture exercise

The comparison module describes a hypothetical system using HCL values and outputs. There are no cloud resources in the configuration. The existing ECS task template is historical and does not implement this design.

```mermaid
flowchart TD
  A[Viewer] --> B[ALB with TLS]
  B --> C[Private web task on 5000]
  D[Private worker task] --> E[Approved HTTPS probes]
  C --> F[Restricted egress]
  D --> F
  F --> G[Existing Atlas via TLS]
  H[Immutable image in ECR] --> C
  H --> D
  C --> I[Separate log groups]
  D --> I
```

In the exercise, only the ALB accepts inbound HTTPS. Only its security group can reach web port 5000. Readiness selects backends and liveness checks the process. Never publish a worker port. Both tasks run from the same reviewed digest with distinct commands. Use private subnets with a reviewed egress policy, trusted DNS, pinned HTTPS checks, restricted service endpoints and one modeled NAT address allowed by Atlas. A NAT gateway alone does not filter destinations. A single gateway also creates a shared failure point. Keep the existing database, with distinct accounts and environment boundaries. No changes to real access lists are required.

## Cost exercise

The authorized AWS budget is **USD 0**. The comparison uses fictional unit prices for arithmetic in a 720-hour month labeled us-east-1. These numbers are neither AWS quotes nor observed bills. No cost threshold in Terraform can enforce a billing cap. The safeguard here is excluding provisioning and disabling publication.

| Item | Illustrative calculation in USD |
| --- | --- |
| Web and worker | 2 × 720 × 0.015 = 21.60 |
| Load balancer and capacity | 720 × (0.025 + 0.008) = 23.76 |
| NAT and processing | 720 × 0.05 + 7.2 GB × 0.05 = 36.36 |
| Three IPv4 addresses | 3 × 720 × 0.005 = 10.80 |
| Egress | 7.2 GB × 0.10 = 0.72 |
| Log ingestion and seven-day storage | 1.44 GB × 0.50 + 1.44 × 7/30 × 0.03 ≈ 0.73 |
| Image storage and four secret references | 0.5 GB × 0.10 + 4 × 0.40 = 1.65 |
| Fictional total | 95.62 |

The zero-hour test still reports 1.65 for retained data. This assumes the gateway, load balancer and addresses are also absent. Actual prices, cross-zone traffic, DNS, policy enforcement, Atlas, Vercel and CI usage are unpriced. Revisit them only if the hosting decision changes.

## Identity and recovery exercise

- The theoretical OIDC publisher binds the exact repository and PortfolioModel environment, with a main-only environment rule and STS audience. Limit uploads to the modeled ECR repository. Authorization token retrieval is separate. No role creation, pass-role, service changes or database access. No trust or environment is installed.
- Each task execution role would pull its image, append to its own log group and retrieve only the listed secret references. Restrict decryption to the relevant key. Runtime roles have zero cloud permissions. The worker never receives the record token.
- For a rotation rehearsal describe a new managed version, independent synthetic checks, then revocation of the former version. On failure revert the reference to a known good version and repeat the checks. For compromise revoke immediately and replace. Never store secret material in HCL, logs, plans or outputs.
- Cleanup is local. The script removes its temporary workspace on exit. No apply or destroy step exists. In a design review account for lingering tasks, listeners, NAT, addresses, images, logs and secrets after shutdown. Keep Atlas and existing hosting outside the exercise.
