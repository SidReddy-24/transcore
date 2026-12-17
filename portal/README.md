# TransCore account and activation portal

Next.js portal for email/password accounts, email verification, administrator approval, adjustable demo periods, and signed Windows app activation. The portal is designed for Vercel with PostgreSQL from the Vercel Marketplace (Neon is the tested deployment target).

## Deploy

1. Create a Vercel project using the `portal` directory as the project root.
2. Create a Neon PostgreSQL database from Vercel Marketplace and add its pooled connection string as `DATABASE_URL`.
3. Add these environment variables in Vercel:
   - `NEXT_PUBLIC_APP_URL` and `BETTER_AUTH_URL`: the deployed HTTPS URL, for example `https://access.example.com`.
   - `BETTER_AUTH_SECRET`: a random secret of at least 32 bytes (`openssl rand -base64 32`).
   - `RESEND_API_KEY` and `AUTH_EMAIL_FROM`: a Resend API key and sender address on a verified email domain. Email is required for account verification and password reset.
   - `TRANSCORE_ADMIN_EMAIL`: the exact email address that will have the admin approval screen. Register and verify this account after deploy.
   - `TRANSCORE_LICENSE_PRIVATE_KEY`: the PEM private key from `.private/TransCore-portal-license-private.pem`. Keep it only in Vercel's encrypted environment settings; never commit or share it. Preserve newlines, or enter the value with `\n` between PEM lines.
4. Deploy, then in Vercel's project terminal or a local shell with production `DATABASE_URL` set, run `npm run db:migrate` from this directory. The migration is safe to rerun.
5. Open `/login`, register the configured admin email, and verify it. The admin opens `/admin`; all other verified accounts wait for approval there.
6. Set `portal_url.txt` beside `TransCore.exe` in the Windows package to the deployed portal URL. Launch TransCore, click **Login and get activation key**, sign in on the website, then copy the key and paste it into the app. The key is tied to the app's Computer ID. The admin sets each customer's trial length from 1 to 365 days; the timer starts when approved.

## Local development

Copy `.env.example` to `.env.local`, fill the settings, run `npm install`, `npm run db:migrate`, and `npm run dev`. Use a test PostgreSQL database and a verified Resend sender.

## Operational behavior and secrets

- Passwords and sessions are handled by Better Auth; email must be verified before a Windows device can receive a license.
- Every new customer defaults to pending. Only the configured admin email can approve, deny, or revoke accounts.
- The Vercel server signs a machine-bound license. The Windows executable contains only the matching public verification key.
- The website issues a signed key only after approval. The customer copies it into the native app; there is no automatic device pairing or license polling. A pasted key stays locally valid until its signed expiry. Revocation prevents new keys; keys already issued remain valid until expiry. Do not put the private signing key in the desktop package, GitHub repository, or a public environment variable.
- Trial timing is server-controlled. Changing the Windows clock cannot extend the signed expiry.

## Database and runtime

`npm run db:migrate` applies the Better Auth and TransCore customer-access tables in order. Vercel functions use the Node.js runtime and a small PostgreSQL pool for serverless use.
