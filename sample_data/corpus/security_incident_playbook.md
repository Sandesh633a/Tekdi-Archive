# Security & Incident Response Playbook

## 1. Authentication and Access Control
All production systems require phishing-resistant Multi-Factor Authentication (MFA). Passwords must be at least 14 characters long, stored only in the approved password manager, and never committed to Git repositories. Service accounts use short-lived OIDC tokens rotated every 24 hours.

## 2. Incident Severity SLA Table

| Severity | Definition | Initial Ack SLA | Resolution Target | Escalation Owner |
| --- | --- | --- | --- | --- |
| P1 (Critical) | Active data breach or total production outage | 15 minutes | 4 hours | CISO & VP Engineering |
| P2 (High) | Partial outage or degraded authentication | 30 minutes | 12 hours | On-Call SRE Lead |
| P3 (Medium) | Non-critical bug or single-team tool failure | 4 business hours | 3 business days | Service Owner |
| P4 (Low) | Cosmetic issue or documentation gap | 2 business days | Next sprint | Product Backlog |

## 3. Data Breach Notification
Any confirmed personal data breach involving EU or Indian customer records must be escalated to the Data Protection Officer (DPO) within 2 hours of discovery. Regulatory notification for GDPR incidents must be filed within 72 hours.

## 4. Log Retention and Auditability
Structured JSON application logs and RAG query traces (excluding raw secrets) are retained for 90 days in hot storage and 365 days in immutable cold archive.
