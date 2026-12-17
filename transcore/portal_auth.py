"""Offline verification and activation of signed TransCore portal keys."""
from __future__ import annotations

import base64
import json
import os
import time
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .licensing import machine_fingerprint


class PortalAuthError(ValueError):
    pass


class PortalAuthManager:
    """A customer gets a signed key from the website and pastes it into the app."""

    def __init__(self, app_dir: str | Path):
        self.app_dir = Path(app_dir)
        config = self.app_dir / "portal_url.txt"
        self.base_url = config.read_text(encoding="utf-8").strip().rstrip("/") if config.exists() else ""
        parsed_url = urlsplit(self.base_url)
        self.secure_url = bool(parsed_url.netloc and (parsed_url.scheme == "https" or (
            parsed_url.scheme == "http" and parsed_url.hostname in ("localhost", "127.0.0.1"))))
        self.enabled = bool(self.base_url and "YOUR-VERCEL" not in self.base_url.upper()
                            and "YOUR_APP" not in self.base_url.upper()
                            and "EXAMPLE.COM" not in self.base_url.upper())
        self.machine_id = machine_fingerprint()
        state_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "TransCore"
        self.license_path = state_dir / "activation-key.txt"
        self._license_payload: dict[str, Any] | None = None
        self._message = ""
        if self.license_path.exists():
            try:
                payload = self._decode_key(self.license_path.read_text(encoding="utf-8").strip())
                if payload.get("machine_id") == self.machine_id:
                    self._license_payload = payload
            except Exception as exc:
                self._message = f"Saved activation key could not be verified: {exc}"

    def open_activation_page(self) -> dict[str, str]:
        if not self.enabled:
            raise PortalAuthError("The portal URL is not configured. Set portal_url.txt to your deployed HTTPS portal URL.")
        if not self.secure_url:
            raise PortalAuthError("Set portal_url.txt to the deployed HTTPS activation website URL.")
        url = f"{self.base_url}/activate?machine_id={quote(self.machine_id)}"
        webbrowser.open_new_tab(url)
        return {"activation_url": url, "machine_id": self.machine_id,
                "message": "The activation website opened in your browser. Copy its key and paste it here."}

    def install_activation_key(self, activation_key: str) -> dict[str, Any]:
        payload = self._decode_key(activation_key.strip())
        if payload.get("machine_id") != self.machine_id:
            raise PortalAuthError("This activation key was issued for a different computer. Generate a key using the PC ID shown here.")
        expires_at = int(payload.get("expires_at", 0))
        if expires_at <= int(time.time()):
            raise PortalAuthError("This activation key has expired. Sign in to the portal and request a new key.")
        self.license_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.license_path.with_suffix(".tmp")
        temporary.write_text(activation_key.strip(), encoding="utf-8")
        os.replace(temporary, self.license_path)
        self._license_payload = payload
        self._message = ""
        return self.status()

    def _decode_key(self, activation_key: str) -> dict[str, Any]:
        parts = activation_key.strip().split(".")
        if len(parts) != 3 or parts[0] != "TC1":
            raise PortalAuthError("Activation key format is invalid. Copy the complete key from the website.")
        if len(activation_key) > 4096:
            raise PortalAuthError("Activation key is too long. Copy the complete key from the website.")
        try:
            payload_bytes = base64.b64decode(parts[1] + "=" * (-len(parts[1]) % 4), altchars=b"-_", validate=True)
            signature = base64.b64decode(parts[2] + "=" * (-len(parts[2]) % 4), altchars=b"-_", validate=True)
            public_key_path = Path(__file__).with_name("portal_license_public_key.pem")
            public_key = serialization.load_pem_public_key(public_key_path.read_bytes())
            if not isinstance(public_key, Ed25519PublicKey):
                raise PortalAuthError("The installed TransCore verification key is invalid.")
            public_key.verify(signature, payload_bytes)
            payload = json.loads(payload_bytes.decode("ascii"))
        except PortalAuthError:
            raise
        except Exception as exc:
            raise PortalAuthError("Activation key is invalid or damaged. Copy the complete key from the website.") from exc
        if payload.get("product") != "TransCore" or payload.get("type") != "online":
            raise PortalAuthError("This activation key is for another product.")
        return payload

    def status(self) -> dict[str, Any]:
        payload = self._license_payload or {}
        expires_at = int(payload.get("expires_at", 0)) or None
        remaining = max(0, expires_at - int(time.time())) if expires_at else 0
        valid = bool(self.enabled and payload and payload.get("machine_id") == self.machine_id and remaining > 0)
        if valid:
            message = ""
        elif not self.enabled:
            message = "Online activation is not configured for this package."
        elif expires_at and remaining <= 0:
            message = "The activation key has expired. Sign in to the portal to request a new key."
        else:
            message = self._message or "Sign in to the activation website, get a key, and paste it here to unlock TransCore."
        return {"valid": valid, "type": "portal", "machine_id": self.machine_id,
                "email": payload.get("email", ""), "trial_days": payload.get("trial_days"),
                "remaining_seconds": remaining if expires_at else None,
                "expires_at": expires_at, "message": message}
