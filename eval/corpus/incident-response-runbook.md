---
title: Production incident response runbook
format: html
---
# When to use this runbook

Use this runbook when a production system that customers or depots rely on is down, slow or giving wrong results. Security incidents follow the security incident procedure in the information security policy; if an outage might be caused by an attack, page Security as well.

# Severity levels

| Severity | Meaning | Example | First response |
|---|---|---|---|
| SEV1 | Customers or depots cannot work | Route planning down for all depots | 15 minutes, any time |
| SEV2 | Major feature broken or badly degraded | Tracking updates delayed by over an hour | 30 minutes, any time |
| SEV3 | Minor feature broken, workaround exists | One report failing to export | Next working day |
| SEV4 | Cosmetic or internal-only | Typo in an internal dashboard | Backlog |

# Declaring an incident

Anyone can declare an incident by typing /incident in the chat app. It creates an incident channel and pages the on-call engineer for the affected service. If nobody acknowledges a SEV1 or SEV2 page within 10 minutes, the page goes to the secondary on-call, then to the engineering manager on call.

# Roles

1. Incident commander: runs the response, decides, and keeps the timeline. For SEV1 this is the engineering manager on call.
2. Communications lead: posts customer-facing updates on the status page every 30 minutes for SEV1 and every hour for SEV2.
3. Subject experts: investigate and fix, reporting to the commander.

# Fixing

Restore service first, then find the cause. Prefer rollback over a forward fix when a recent deployment is a suspect. Any change during an incident needs the commander's approval, which can be given in the incident channel.

# Closing and the review

The commander closes the incident when service is back to normal for 30 minutes. Every SEV1 and SEV2 gets a blameless review within five working days. The review lists what happened, why, and actions with owners and due dates. Actions from SEV1 reviews are due within 30 days.
