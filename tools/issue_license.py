#!/usr/bin/env python3
"""Issue TransCore offline activation keys. Keep the signing private key offline."""
from __future__ import annotations
import argparse
import base64
import csv
import datetime as dt
import json
import uuid
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from transcore.licensing import (PRODUCT, activation_code,
                                 canonical_json, machine_fingerprint)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--private-key', type=Path, default=Path('.private/TransCore-license-private.pem'))
    parser.add_argument('--ledger', type=Path, default=Path('.private/issued-licenses.csv'))
    sub = parser.add_subparsers(dest='command', required=True)
    keygen = sub.add_parser('keygen', help='create the issuer keypair once; never share the private key')
    keygen.add_argument('--public-key', type=Path, default=Path('transcore/license_public_key.pem'))
    keygen.add_argument('--force', action='store_true', help='replace existing keys; invalidates all issued licenses')
    sub.add_parser('machine-id', help='print the machine ID used for a paid license')
    sub.add_parser('list', help='show the local register of issued licenses')
    demo = sub.add_parser('demo', help='issue a signed demo license')
    demo.add_argument('--customer', required=True, help='customer or organization name for your records')
    demo.add_argument('--email', default='', help='optional customer contact email for your records')
    demo.add_argument('--days', type=int, default=7, help='trial duration, 1 to 30 days (default: 7)')
    demo.add_argument('--expires-on', help='optional fixed expiry date in YYYY-MM-DD (overrides --days)')
    demo.add_argument('--machine-id', action='append', required=True,
                      help='PC ID; pass twice for primary and standby')
    demo.add_argument('--output', type=Path, default=Path('TransCore.license'))
    paid = sub.add_parser('paid', help='issue a paid key for one PC or a primary/standby pair')
    paid.add_argument('--customer', required=True, help='customer or organization name for your records')
    paid.add_argument('--email', default='', help='optional customer contact email for your records')
    paid.add_argument('--machine-id', action='append', required=True,
                      help='PC ID shown in TransCore; pass twice for primary and standby')
    paid.add_argument('--max-channels', type=int, default=50)
    paid.add_argument('--expires-on', help='optional expiry date in YYYY-MM-DD; omit for perpetual')
    paid.add_argument('--output', type=Path, default=Path('TransCore.license'))
    args = parser.parse_args()
    if args.command == 'machine-id':
        print(machine_fingerprint())
        return 0
    if args.command == 'list':
        if not args.ledger.is_file():
            print(f'No issued-license register yet: {args.ledger}')
            return 0
        with args.ledger.open(newline='', encoding='utf-8') as source:
            rows = list(csv.DictReader(source))
        if not rows:
            print('The issued-license register is empty.')
            return 0
        for row in rows:
            print(f"{row['issued_at_utc']} | {row['license_id']} | {row['customer']} | "
                  f"{row['type']} {row['term']} | expires {row['expires_on'] or 'perpetual'} | "
                  f"{row['machine_ids']} | max {row['max_channels']} | {row['output_file']}")
        return 0
    if args.command == 'keygen':
        if (args.private_key.exists() or args.public_key.exists()) and not args.force:
            parser.error('a key file already exists; use --force only when intentionally replacing the keypair')
        args.private_key.parent.mkdir(parents=True, exist_ok=True)
        args.public_key.parent.mkdir(parents=True, exist_ok=True)
        key = Ed25519PrivateKey.generate()
        private = key.private_bytes(serialization.Encoding.PEM,
                                    serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption())
        args.private_key.write_bytes(private)
        try:
            args.private_key.chmod(0o600)
        except OSError:
            pass
        args.public_key.write_bytes(key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        print(f'Created private signing key at {args.private_key} (keep offline; do not commit or share).')
        print(f'Installed public verification key at {args.public_key}.')
        return 0
    if not args.private_key.is_file():
        parser.error(f"private signing key not found: {args.private_key}")
    key = serialization.load_pem_private_key(args.private_key.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        parser.error('private signing key must be Ed25519')
    license_id = f'TC-{args.command.upper()}-{uuid.uuid4().hex[:12].upper()}'
    issued_at = int(dt.datetime.now(dt.timezone.utc).timestamp())
    payload = {'product': PRODUCT, 'license_id': license_id, 'type': args.command,
               'issued_at': issued_at}
    expires_at = None
    if args.command == 'demo':
        if not 1 <= args.days <= 30:
            parser.error('--days must be between 1 and 30')
        payload['max_channels'] = 50
        machine_ids = [value.strip().upper() for value in args.machine_id]
        if not 1 <= len(machine_ids) <= 2:
            parser.error('provide one or two --machine-id values')
        if len(set(machine_ids)) != len(machine_ids):
            parser.error('the machine IDs must be distinct')
        if any(len(value) != 32 or any(c not in '0123456789ABCDEF' for c in value)
               for value in machine_ids):
            parser.error('each --machine-id must be the 32-character ID shown in TransCore')
        payload['machine_ids'] = machine_ids
        if args.expires_on:
            try:
                expires_at = int((dt.datetime.strptime(args.expires_on, '%Y-%m-%d')
                                  .replace(tzinfo=dt.timezone.utc) + dt.timedelta(days=1)
                                  - dt.timedelta(seconds=1)).timestamp())
            except ValueError:
                parser.error('--expires-on must use YYYY-MM-DD')
        else:
            expires_at = issued_at + args.days * 24 * 60 * 60
        if not issued_at < expires_at <= issued_at + 30 * 24 * 60 * 60:
            parser.error('demo expiry must be in the future and no more than 30 days away')
        payload['expires_at'] = expires_at
    else:
        machine_ids = [value.strip().upper() for value in args.machine_id]
        if not 1 <= len(machine_ids) <= 2:
            parser.error('provide one or two --machine-id values (for primary and standby)')
        if len(set(machine_ids)) != len(machine_ids):
            parser.error('the machine IDs must be distinct')
        if any(len(value) != 32 or any(c not in '0123456789ABCDEF' for c in value)
               for value in machine_ids):
            parser.error('each --machine-id must be the 32-character ID shown in TransCore')
        if not 1 <= args.max_channels <= 2000:
            parser.error('--max-channels must be between 1 and 2000')
        payload['machine_ids'] = machine_ids
        payload['max_channels'] = args.max_channels
        if args.expires_on:
            try:
                expiry = (dt.datetime.strptime(args.expires_on, '%Y-%m-%d')
                          .replace(tzinfo=dt.timezone.utc) + dt.timedelta(days=1)
                          - dt.timedelta(seconds=1))
            except ValueError:
                parser.error('--expires-on must use YYYY-MM-DD')
            payload['expires_at'] = int(expiry.timestamp())
        else:
            payload['expires_at'] = None
    payload_bytes = canonical_json(payload)
    signature = key.sign(payload_bytes)
    envelope = {'payload': base64.b64encode(payload_bytes).decode('ascii'),
                'signature': base64.b64encode(signature).decode('ascii')}
    args.output.write_text(json.dumps(envelope, indent=2) + '\n', encoding='utf-8')
    args.ledger.parent.mkdir(parents=True, exist_ok=True)
    fields = ['issued_at_utc', 'license_id', 'customer', 'email', 'type', 'term',
              'expires_on', 'machine_ids', 'max_channels', 'output_file']
    needs_header = not args.ledger.exists() or args.ledger.stat().st_size == 0
    with args.ledger.open('a', newline='', encoding='utf-8') as target:
        writer = csv.DictWriter(target, fieldnames=fields)
        if needs_header:
            writer.writeheader()
        expires_on = (dt.datetime.fromtimestamp(expires_at, dt.timezone.utc).date().isoformat()
                      if expires_at is not None else '')
        term = (f"{args.days} days from issue" if args.command == 'demo' and not args.expires_on else
                f"through {expires_on}" if expires_on else 'perpetual')
        writer.writerow({
            'issued_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
            'license_id': license_id,
            'customer': args.customer.strip(),
            'email': args.email.strip(),
            'type': args.command,
            'term': term,
            'expires_on': expires_on,
            'machine_ids': ','.join(payload.get('machine_ids', [])),
            'max_channels': payload.get('max_channels', 50),
            'output_file': str(args.output),
        })
    print(f'Wrote {args.output} ({license_id})')
    print(f'Logged issuance in {args.ledger}. View entries with: python tools/issue_license.py list')
    print('\nActivation key (send this to the customer):')
    print(activation_code(payload_bytes, signature))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
