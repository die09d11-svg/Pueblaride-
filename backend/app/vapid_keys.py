from __future__ import annotations

import base64
import os
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def main() -> None:
    out_dir = Path(os.getenv('VAPID_OUTPUT_DIR', '/app/secrets'))
    out_dir.mkdir(parents=True, exist_ok=True)
    private_key = ec.generate_private_key(ec.SECP256R1())
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    private_path = out_dir / 'vapid_private.pem'
    private_path.write_bytes(private_pem)
    private_path.chmod(0o644)

    public_raw = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    public_key = base64.urlsafe_b64encode(public_raw).rstrip(b'=').decode('ascii')
    (out_dir / 'vapid_public.txt').write_text(public_key + '\n', encoding='utf-8')

    print('VAPID_PRIVATE_KEY=/app/secrets/vapid_private.pem')
    print(f'VAPID_PUBLIC_KEY={public_key}')
    print('VAPID_SUBJECT=mailto:admin@tudominio.mx')


if __name__ == '__main__':
    main()
