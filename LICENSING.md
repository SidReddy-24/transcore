# TransCore licensing workflow

## Customer experience

```mermaid
flowchart TD
    A[Customer receives licensed TransCore folder] --> B[Launch TransCore.exe]
    B --> C[Seven-day trial starts on first launch]
    C --> D[Dashboard shows trial time and PC ID]
    D --> E{Customer buys?}
    E -->|Not yet| F[Trial runs until expiry]
    F --> G[Processing stops; activation screen remains available]
    E -->|Yes| H[Customer sends PC ID or both HA node IDs]
    H --> I[TransCore verifies payment and issues signed activation key]
    I --> J[Customer pastes key into the app]
    J --> K[App verifies signature, PC binding, expiry and channel cap offline]
    K --> L[Paid entitlement activates; no website or internet is required]
```

The customer activates each computer in a primary/standby pair with the same
key. The key lists both machine IDs and grants up to 50 configured programs by
default. The app stores an activated copy under the Windows user's
`%LOCALAPPDATA%\TransCore` folder, so installation-folder write permission is
not needed. For a single server, issue a key with one `--machine-id`.

## Internal issuance after payment

1. Keep `.private/TransCore-license-private.pem` offline and backed up securely.
   Never put it in GitHub, a customer ZIP, email, or the TransCore install folder.
2. Ask the customer to open TransCore and send the PC ID shown in the license
   banner. For failover, collect both node IDs. IDs are stable Windows machine
   GUID fingerprints and do not depend on which network card is selected.
3. Confirm the entitlement (demo duration or paid status, program cap and
   allowed server count) using your normal sales process.
4. On your issuer computer, install the project dependency once with
   `python -m pip install cryptography`. From the repository root, issue the
   requested key. For a five-day demo bound to a primary/standby pair:

   ```powershell
   python tools/issue_license.py demo --customer "Customer Name" --email customer@example.com --days 5 --machine-id PRIMARY_PC_ID --machine-id STANDBY_PC_ID --output customer-demo.json
   ```

   For a paid primary/standby pair:

   ```powershell
   python tools/issue_license.py paid --customer "Customer Name" --email customer@example.com --machine-id PRIMARY_PC_ID --machine-id STANDBY_PC_ID --max-channels 50 --output customer-license.json
   ```

   For a dated entitlement, add `--expires-on YYYY-MM-DD`. Omit it for a
   perpetual software license. The command prints a `TC1.…` activation key;
   send that key to the customer through your chosen customer channel.
5. The customer pastes the key into **Activate TransCore** on both servers.
6. To review your local issue register later, run `python tools/issue_license.py
   list`. It records customer, issue time, term/expiry, PC IDs, channel cap, and
   output file in the ignored `.private/issued-licenses.csv` file.

Demo durations can be set from one to 30 days. The committed Windows package
starts with the standard seven-day trial on first launch. An individually
issued, device-bound demo key starts its signed duration when that key is
activated. Re-entering that same demo key does not restart its timer; a new
duration requires you to issue a new key, which the local register records.

The local register records when you issued a key. Since the application works
offline, it cannot tell you when a customer first launches or activates a key.
The customer can share the on-screen remaining time. For paid keys with a set
expiry date, the register lists that date.

An activation key is a signed entitlement, not a password. Do not share a key
with a different customer: it is bound to the listed PC IDs. To move the
installation to replacement hardware, confirm the change and issue a new key.

## First-time signing-key setup

The repository's public verification key and the packaged seven-day trial must
come from the same keypair. If no private key exists in your secure issuer
storage, generate one once from the repository root:

```powershell
python tools/issue_license.py keygen
```

This creates the ignored private key under `.private/` and updates
`transcore/license_public_key.pem`. Keep the private key in protected offline
backup. The seven-day package license must then be re-issued before building a
licensed package:

```powershell
python tools/issue_license.py demo --output TransCore.license
```

Commit the updated public verification key and demo license with the build.
Never use `keygen --force` after sending licenses unless you intend to replace
the signing key and reissue every customer's activation key.

## Current limits

- The licensed product enforces signed keys, local PC binding, optional expiry,
  and maximum configured program count without contacting a licensing server.
- A fully offline license cannot be instantly revoked remotely. For a refund,
  dispute or machine replacement, issue a replacement entitlement; remote
  revocation would require an online service and periodic connectivity.
- Trial clock rollback is detected using protected local state. No local-only
  licensing mechanism can be made impossible to bypass by a determined PC
  administrator. Keep the private signing key secure and treat activation keys
  as customer-specific.
