# Incident response plan (short)

Aligned with CERT-In Directions (28 April 2022) and the DPDP Act 2023 / Rules 2025. "Aligned" = designed to
meet them, not certified. Demo deployment: the team lead is the incident owner.

## 1. Detect
- Uptime Kuma alert, failed-login spikes, audit-chain verify failure (Trust & Scale Centre button 1),
  a scan finding, or a report from a user.

## 2. First hour
1. Write down what is known, with times (UTC). Keep every log; do not delete anything.
2. Contain: switch off the affected feature flag; revoke tokens (rotate TOKEN_SIGNING_KEY = everyone logs in
   again); rotate WORKER_TOKEN and re-issue the worker certificate if the AI link is involved; block IPs with
   OPS_ALLOW_CIDRS / the server firewall.
3. Run the audit verify and save the result.

## 3. Report (real deployment)
- **CERT-In within 6 hours** of noticing a reportable incident (incident@cert-in.org.in, in the CERT-In format).
- Personal data breach: inform the **Data Protection Board** and the **affected people** as the DPDP Rules require.
- Logs are kept **180 days**, in India (CERT-In), with synced clocks (NTP, UTC).

## 4. Recover
- Restore from the newest encrypted backup if data was damaged (`infra/deploy/restore_test.sh` proves backups
  restore; real restore uses the same steps into production after a fresh backup of the damaged state).
- Roll back the code: `REF=<last good tag> bash infra/deploy/deploy.sh ...` (under a minute).

## 5. Learn
- Short write-up within 7 days: cause, impact, what changed. Add a test that would have caught it.
