#!/usr/bin/env python3
"""Issue a signed TransCore demo or machine-bound paid license (issuer only)."""
from __future__ import annotations
import argparse
import base64
import datetime as dt
import json
import uuid
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from transcore.licensing import DEMO_DURATION_SECONDS, PRODUCT, canonical_json, machine_fingerprint


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--private-key', type=Path, default=Path('.private/TransCore-license-private.pem'))
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('machine-id', help='print the machine ID used for a paid license')
    demo = sub.add_parser('demo', help='issue a signed demo license')
    demo.add_argument('--hours', type=int, default=72)
    demo.add_argument('--output', type=Path, default=Path('TransCore.license'))
    paid = sub.add_parser('paid', help='issue a paid license bound to one PC')
    paid.add_argument('--machine-id', required=True)
    paid.add_argument('--expires-on', help='optional expiry date in YYYY-MM-DD; omit for perpetual')
    paid.add_argument('--output', type=Path, default=Path('TransCore.license'))
    args = parser.parse_args()
    if args.command == 'machine-id':
        print(machine_fingerprint())
        return 0
    if not args.private_key.is_file():
        parser.error(f"private signing key not found: {args.private_key}")
    key = serialization.load_pem_private_key(args.private_key.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        parser.error('private signing key must be Ed25519')
    license_id = f'TC-{args.command.upper()}-{uuid.uuid4().hex[:12].upper()}'
    payload = {'product': PRODUCT, 'license_id': license_id, 'type': args.command}
    if args.command == 'demo':
        if args.hours < 1 or args.hours > 168:
            parser.error('--hours must be between 1 and 168')
        payload['duration_seconds'] = args.hours * 3600
    else:
        machine_id = args.machine_id.strip().upper()
        if len(machine_id) != 32 or any(c not in '0123456789ABCDEF' for c in machine_id):
            parser.error('--machine-id must be the 32-character ID shown in TransCore')
        payload['machine_id'] = machine_id
        if args.expires_on:
            try:
                expiry = dt.datetime.strptime(args.expires_on, '%Y-%m-%d').replace(tzinfo=dt.timezone.utc)
            except ValueError:
                parser.error('--expires-on must use YYYY-MM-DD')
            payload['expires_at'] = int(expiry.timestamp())
        else:
            payload['expires_at'] = None
    payload_bytes = canonical_json(payload)
    envelope = {'payload': base64.b64encode(payload_bytes).decode('ascii'),
                'signature': base64.b64encode(key.sign(payload_bytes)).decode('ascii')}
    args.output.write_text(json.dumps(envelope, indent=2) + '\n', encoding='utf-8')
    print(f'Wrote {args.output} ({license_id})')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
