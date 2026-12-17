"""Browser-assisted customer sign-in and verification of online entitlements."""
from __future__ import annotations

import base64
import json
import os
import platform
import socket
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .licensing import canonical_json, machine_fingerprint


class PortalAuthError(RuntimeError):
    pass


class PortalAuthManager:
    """Require a fresh browser authorization for each packaged app launch."""

    def __init__(self, app_dir: str | Path):
        self.app_dir = Path(app_dir)
        config = self.app_dir / "portal_url.txt"
        self.base_url = config.read_text(encoding="utf-8").strip().rstrip("/") if config.exists() else ""
        parsed_url = urlsplit(self.base_url)
        secure_url = parsed_url.scheme == "https" or (
            parsed_url.scheme == "http" and parsed_url.hostname in ("localhost", "127.0.0.1"))
        self.enabled = bool(parsed_url.netloc and secure_url and "YOUR-VERCEL" not in self.base_url.upper()
                            and "YOUR_APP" not in self.base_url.upper()
                            and "EXAMPLE.COM" not in self.base_url.upper())
        self.machine_id = machine_fingerprint()
        state_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "TransCore"
        self.license_path = state_dir / "online-license.json"
        self._lock = threading.RLock()
        self._device_code = ""
        self._session_device_code = ""
        self._user_code = ""
        self._pending_message = ""
        self._authenticated_this_run = False
        self._license_payload: dict[str, Any] | None = None
        if self.license_path.exists():
            try:
                self._license_payload = self._verify(json.loads(self.license_path.read_text(encoding="utf-8")))
            except Exception:
                self._license_payload = None

    def _post(self, path: str, body: dict[str, Any], timeout: int = 15) -> dict[str, Any]:
        req = Request(self.base_url + path,
                      data=json.dumps(body).encode("utf-8"),
                      headers={"Content-Type": "application/json", "Accept": "application/json"},
                      method="POST")
        try:
            with urlopen(req, timeout=timeout) as response:
                result = json.loads(response.read().decode("utf-8") or "{}")
        except HTTPError as exc:
            try:
                detail = json.loads(exc.read().decode("utf-8") or "{}")
            except Exception:
                detail = {}
            raise PortalAuthError(str(detail.get("error") or f"Portal request failed ({exc.code}).")) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise PortalAuthError(f"Could not reach the TransCore portal: {exc}") from exc
        if not isinstance(result, dict):
            raise PortalAuthError("The TransCore portal returned an invalid response.")
        return result

    def start_login(self) -> dict[str, Any]:
        if not self.enabled:
            raise PortalAuthError("The portal URL is not configured. Set portal_url.txt to your deployed HTTPS portal URL.")
        with self._lock:
            result = self._post("/api/desktop/device", {
                "machineId": self.machine_id,
                "deviceName": platform.node() or socket.gethostname() or "Windows computer",
            })
            self._device_code = str(result.get("deviceCode", ""))
            self._user_code = str(result.get("verificationUri", "").split("user_code=")[-1])
            if len(self._device_code) < 40 or not result.get("verificationUri"):
                raise PortalAuthError("The portal returned an invalid device authorization request.")
            self._pending_message = "Finish sign-in and authorize this computer in your browser."
            webbrowser.open_new_tab(str(result["verificationUri"]))
            return {"status": "pending", "message": self._pending_message,
                    "verification_uri": result["verificationUri"],
                    "user_code": self._user_code,
                    "expires_in": int(result.get("expiresIn", 600)),
                    "poll_interval": int(result.get("pollInterval", 3))}

    def poll(self) -> dict[str, Any]:
        with self._lock:
            if not self._device_code:
                return self.status()
            try:
                response = self._post("/api/desktop/poll", {"deviceCode": self._device_code})
            except PortalAuthError as exc:
                self._pending_message = str(exc)
                return self.status()
            state = response.get("status")
            if state == "authorized":
                envelope = response.get("license")
                try:
                    payload = self._verify(envelope)
                except Exception as exc:
                    self._pending_message = f"The portal license could not be verified: {exc}"
                    return self.status()
                if payload.get("machine_id") != self.machine_id:
                    self._pending_message = "This license was issued for another computer."
                    return self.status()
                if int(payload.get("expires_at", 0)) <= int(time.time()):
                    self._pending_message = "The demo period has expired. Contact TransCore to purchase a license."
                    self._authenticated_this_run = False
                    self._device_code = ""
                    return self.status()
                self.license_path.parent.mkdir(parents=True, exist_ok=True)
                temp = self.license_path.with_suffix(".tmp")
                temp.write_text(json.dumps(envelope, separators=(",", ":")), encoding="utf-8")
                os.replace(temp, self.license_path)
                self._license_payload = payload
                self._authenticated_this_run = True
                self._session_device_code = self._device_code
                self._pending_message = "Signed in and licensed for this Windows computer."
                self._device_code = ""
                self._user_code = ""
            elif state in ("expired", "denied", "invalid"):
                self._authenticated_this_run = False
                self._device_code = ""
                self._pending_message = "The pairing request expired or was denied. Start sign-in again."
            elif state != "pending":
                self._pending_message = "Waiting for the browser authorization to finish."
            return self.status()

    def refresh_entitlement(self) -> dict[str, Any]:
        """Refresh approval and expiry during this app session; network outages use the signed expiry."""
        with self._lock:
            if not self._session_device_code or not self._authenticated_this_run:
                return self.status()
            try:
                response = self._post("/api/desktop/poll", {"deviceCode": self._session_device_code})
            except PortalAuthError:
                return self.status()
            if response.get("status") == "denied":
                self._authenticated_this_run = False
                self._pending_message = "Access was revoked or the trial expired. TransCore has been disabled."
                return self.status()
            if response.get("status") == "authorized" and response.get("license"):
                try:
                    payload = self._verify(response["license"])
                    if payload.get("machine_id") != self.machine_id:
                        raise PortalAuthError("license is for another computer")
                    self._license_payload = payload
                    self.license_path.parent.mkdir(parents=True, exist_ok=True)
                    temp = self.license_path.with_suffix(".tmp")
                    temp.write_text(json.dumps(response["license"], separators=(",", ":")), encoding="utf-8")
                    os.replace(temp, self.license_path)
                except Exception as exc:
                    self._authenticated_this_run = False
                    self._pending_message = f"Could not refresh the portal license: {exc}"
            return self.status()

    def _verify(self, envelope: Any) -> dict[str, Any]:
        if not isinstance(envelope, dict):
            raise PortalAuthError("license envelope is missing")
        payload_bytes = base64.b64decode(envelope["payload"], validate=True)
        signature = base64.b64decode(envelope["signature"], validate=True)
        public_key_path = Path(__file__).with_name("portal_license_public_key.pem")
        public_key = serialization.load_pem_public_key(public_key_path.read_bytes())
        if not isinstance(public_key, Ed25519PublicKey):
            raise PortalAuthError("portal verification key is invalid")
        public_key.verify(signature, payload_bytes)
        payload = json.loads(payload_bytes.decode("ascii"))
        if payload.get("product") != "TransCore" or payload.get("type") != "online":
            raise PortalAuthError("license is for another product")
        return payload

    def status(self) -> dict[str, Any]:
        payload = self._license_payload or {}
        expires_at = int(payload.get("expires_at", 0)) or None
        remaining = max(0, expires_at - int(time.time())) if expires_at else 0
        locally_valid = bool(payload and payload.get("machine_id") == self.machine_id and remaining > 0)
        valid = locally_valid and self._authenticated_this_run
        if valid:
            message = ""
        elif locally_valid and not self._authenticated_this_run:
            message = "Sign in to the TransCore customer account to activate this session."
        elif self._pending_message:
            message = self._pending_message
        elif expires_at:
            message = "The demo period has expired. Contact TransCore to purchase a license."
        else:
            message = "Sign in to the TransCore customer account to activate this computer."
        return {"valid": valid, "type": "portal", "machine_id": self.machine_id,
                "email": payload.get("email", ""), "trial_days": payload.get("trial_days"),
                "remaining_seconds": remaining if expires_at else None,
                "expires_at": expires_at, "message": message,
                "login_pending": bool(self._device_code), "user_code": self._user_code}
