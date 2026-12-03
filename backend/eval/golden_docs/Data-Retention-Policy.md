# Data Retention Policy

Effective from January 1, 2026. Applies to all teams handling company, employee, and customer data.

## Retention schedule

- **Employment records** (offer letters, appraisals, exit papers): **3 years** after the employee's exit date.
- **Recruitment data**: resumes and applications of unsuccessful candidates are deleted **12 months** after the hiring decision.
- **Server and application logs**: retained **90 days**, then deleted automatically.
- **Backups**: expire after **35 days**; no backup is kept beyond that window.
- **Statutory financial records**: **7 years**, per regulation.
- **Customer contracts and associated customer data**: **5 years** after contract termination.
- **CCTV footage**: **30 days**.
- **Marketing consent records**: kept while the consent is valid, plus **1 year** after withdrawal.

## Erasure requests

- Data erasure requests (GDPR / DPDP style) must be honored within **30 days** of verification.
- Submit erasure requests to data@acme.example.com.

## Legal holds

- If litigation or a regulator inquiry is reasonably anticipated, a legal hold overrides this schedule: no data covered by the hold may be deleted until Legal releases it in writing.

## Deletion mechanics

- Production data is deleted by automated retention jobs.
- Backups containing deleted data age out naturally within the 35-day window.
