# Offline activation and licensing

TransCore uses offline, PC-bound activation keys. There is no customer login,
website, cloud database, or licensing server in this design.

## Customer workflow

```mermaid
flowchart TD
    A[Customer runs Client Setup] --> B[Setup installs for current Windows user]
    B --> C[Customer launches TransCore]
    C --> D[Customer sends PC ID to TransCore]
    D --> E[TransCore issues signed demo or paid key offline]
    E --> F[Customer pastes key into the app]
    F --> G{Signature, PC ID and expiry valid?}
    G -->|No| H[Stay locked; show reason]
    G -->|Yes| I[Enable licensed channel count]
    I --> J[Expiry reached]
    J --> K[Stop processing; keep activation screen available]
```

For a primary/standby pair, collect both displayed PC IDs and issue one key
bound to both. The customer activates the same key on each node. The default
channel cap is 50. A customer needs only the packaged app folder and the key;
Python and Internet access are not needed to run or activate TransCore.

## Issuing a demo key

The customer runs `TransCore-Client-Setup.exe` from the licensed ZIP. It
installs under `%LOCALAPPDATA%\Programs\TransCore` without admin access and
opens the locked activation screen with the PC ID. From the repository root on
your issuer computer:

```powershell
python -m pip install cryptography
python tools/issue_license.py demo --customer "Customer Name" --days 7 --machine-id CUSTOMER_PC_ID --output customer-demo.json
```

Replace `CUSTOMER_PC_ID` with the exact 32-character ID shown in the app. For a
standby node, add a second `--machine-id STANDBY_PC_ID`. The `--days` clock
starts when you issue the key, not when the customer first pastes it. To use a
calendar expiry instead, pass `--expires-on YYYY-MM-DD`.

The command prints a `TC1.…` activation key. Send that key to the customer via
your chosen channel. The JSON file is your local issuance copy. Demo keys are
limited to 1–30 days, PC-bound, and cryptographically signed. A newly issued
key is a new entitlement; decide whether to extend a trial before issuing it.

For a perpetual paid entitlement:

```powershell
python tools/issue_license.py paid --customer "Customer Name" --machine-id CUSTOMER_PC_ID --max-channels 50 --output customer-paid.json
```

Add `--expires-on YYYY-MM-DD` for a time-limited paid key. The app verifies the
signed fields locally. Altering the expiry, PC IDs, or channel cap invalidates
the signature. Check your local issue ledger with:

```powershell
python tools/issue_license.py list
```

## Protect the issuer key

The signing private key is `.private/TransCore-license-private.pem`. Keep it
offline, backed up securely, and out of GitHub, customer packages, shared
folders, and email. The executable contains only
`transcore/license_public_key.pem`, which can verify signatures but cannot
issue keys. Do not run `keygen --force` after issuing customer keys; replacing
the keypair invalidates all keys signed by the old private key.

The GitHub Actions build packages no generic demo license. A new customer
therefore sees activation required and their own PC ID. Actions builds the
application and its dependencies; license issuance remains an owner-controlled
offline step.

## Practical security limits

This raises the effort needed to bypass licensing; it cannot make a local
Windows program impossible to tamper with. The signed expiry cannot be edited
to create a valid longer key, and reinstalling the application does not restart
it. DPAPI-protected state in the Windows user profile and registry detects an
ordinary clock rollback while that state remains available. Because the
no-admin installer places files inside the user's profile, that user can
replace or patch local files. A determined reverse engineer can also inspect
the executable or restore system state. Offline licensing cannot provide
remote revocation or tell you when a customer first activated. The user-folder
install favors easy setup over the stronger file protection of Program Files.

If a key or state fails verification, TransCore fails closed by disabling
processing and showing an activation message. Keep normal Windows restrictions
on changing system time and MachineGuid. If stronger application-file
protection is required, the customer's IT team can install a protected copy
under Program Files. TransCore never corrupts or deletes customer files as an
anti-tamper action.
