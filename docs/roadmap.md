# Roadmap: each phase closes a gap from the target job posting

| Phase | What to build | Posting language it proves |
|---|---|---|
| **1. Core (this starter)** | Spring Boot validation API, Postgres target, Mongo quarantine, Python generator + reconciliation stats | "data validation pipeline", "data migration and validation", Java, Spring Framework, PostgreSQL, MongoDB, Python, SQL, "statistical methods for the measurement of outcomes" |
| **2. NiFi orchestration** | Build the flow in `docs/nifi-flow.md`, export and commit the flow definition JSON | "automate data migration and validation NiFi pipeline flows" |
| **3. Cross-batch integrity** | Make DUP-001 check the database, not just the current batch. Add a re-submit endpoint for fixed quarantine records | "support data migration and validation efforts for all MVCs" |
| **4. Performance & security** | Load 1M rows; capture `EXPLAIN ANALYZE` before/after indexes; add Spring Security with role-based endpoints; Postgres read-only reporting role | "monitor database performance, scalability, and security", "access and security requirements, tuning" |
| **5. AWS** | Deploy with Terraform: RDS Postgres, DocumentDB or Atlas, ECS Fargate for the API, S3 landing bucket. Encrypt at rest, least-privilege IAM, Secrets Manager | "AWS cloud infrastructure, including cyber security requirements", DevOps |
| **6. CI/CD** | GitHub Actions: `mvn test`, `pytest`, build Docker image, run reconciliation on sample data | "best practices in AWS and DevOps" |
| **7. Reporting** | Metabase dashboard on `v_batch_quality` and `v_expiring_inventory` (SAP BusinessObjects isn't freely available; say so in the README and describe the equivalent Webi report) | "reporting tools such as SAP BusinessObjects ... Web Intelligence" |
| **8. NiFi 2.x upgrade** | Move to NiFi 2.x with HTTPS and single-user auth | "emerging technologies" |

## Write-up to add as you go

Keep a `docs/decisions.md` (lightweight ADRs). Example entries:
- Why rejected records go to MongoDB instead of an error table
- Why validation lives in a Spring service instead of NiFi's ValidateRecord
- What the KS and chi-square tests tell a Government Lead in plain English
