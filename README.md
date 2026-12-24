# Seva Sahayog CRM

Scholarship, disbursal, donor, education, volunteer and staff management for Seva Sahayog Foundation.

Django 5.2, PostgreSQL 16 and Redis, running on Ubuntu 24.04 (WSL on Windows).

## Run

```bash
cd "/mnt/f/Seva Sahyog"
bash setup.sh
```

The first run installs the packages, creates `.env` and the database, and asks you to choose a password for the demo accounts. Open http://localhost:8000. Emails, including sign-in codes, are printed in the terminal.

`bash setup.sh test` runs the tests.

## Demo accounts

| Email | Role |
|---|---|
| master@seva.test | Master Admin |
| scholarship.admin@seva.test | Scholarship Admin |
| staff@seva.test | SSF employee |
| finance@seva.test | Finance |
| donors@seva.test | Donor Admin |
| education@seva.test | Education Admin |
| volunteers@seva.test | Volunteer Admin |
| hr@seva.test | HR Admin |
| teacher@seva.test | Teacher |
| student@seva.test | Student |

Staff roles other than Teacher also need the 6-digit code from the terminal.

## Before real use

- Keep a safe copy of `.env`. Without `FIELD_KEY`, saved government ID numbers cannot be read.
- Never commit `.env`, `private_files/` or database dumps.
- Set `DEBUG=0`, a real email server, HTTPS and daily backups on the hosting server.
- Payments are only recorded. No bank details or payment gateway.
