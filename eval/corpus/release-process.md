---
title: Software release process
format: docx
---
# Principles

Release small changes often. Every change to production goes through code review and the automated pipeline; nobody deploys from their own laptop.

# Code review

Every pull request needs one approval from an engineer on the owning team. Changes to payment, authentication or customer data handling need a second approval from the Security champions group.

# Deploying

The pipeline runs tests, a security scan and a staging deployment. Deployments to production happen from the main branch through the deployment tool, on working days between 09:00 and 16:00 local time.

# Change freeze

There is a change freeze during peak season, from 20 November to 2 January, and on the last working day of each month (for invoicing). During a freeze, only fixes for SEV1 or SEV2 incidents may be deployed, with the engineering manager on call approving.

# Feature flags

New customer-facing features ship behind a feature flag, turned on gradually. Flags must be removed within 60 days of reaching 100%.

# Rolling back

If error rates or latency rise after a deployment, roll back first and investigate after. Every service must be able to roll back to the previous version within 15 minutes.
