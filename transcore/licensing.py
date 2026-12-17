"""Signed offline licenses and a persistent first-run demo timer."""
from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import os
import platform
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


PRODUCT = "TransCore"
DEMO_DURATION_SECONDS = 7 * 24 * 60 * 60


class LicenseError(ValueError):
    pass


def canonical_json(value: dict[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def machine_fingerprint() -> str:
    """Return a stable machine identifier for paid-license binding."""
    machine_value = ""
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"SOFTWARE\Microsoft\Cryptography") as key:
                machine_value = str(winreg.QueryValueEx(key, "MachineGuid")[0])
        except (OSError, ImportError):
            machine_value = ""
    if not machine_value:
        machine_value = platform.node() or "unknown-machine"
    return hashlib.sha256(f"{PRODUCT}:{machine_value}".encode("utf-8")).hexdigest()[:32].upper()


class LicenseManager:
    """Verify the signed license and persist its demo activation time.

    DPAPI protects the local activation record on Windows. A user-profile file
    and a registry copy survive app restarts and package replacement. This is
    an offline licensing check; moving the system clock backwards is rejected.
    """

    def __init__(self, app_dir: str | Path, *, strict: bool = True,
                 state_dir: str | Path | None = None,
                 machine_id: str | None = None,
                 clock: Callable[[], float] = time.time,
                 protector: tuple[Callable[[bytes], bytes], Callable[[bytes], bytes]] | None = None):
        self.app_dir = Path(app_dir)
        self.license_path = self.app_dir / "TransCore.license"
        self.public_key_path = Path(__file__).with_name("license_public_key.pem")
        self.strict = strict
        self.machine_id = machine_id or machine_fingerprint()
        self.clock = clock
        base = Path(state_dir) if state_dir else Path(
            os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / PRODUCT
        self.state_path = base / "license-state.dat"
        if protector:
            self._protect, self._unprotect = protector
        elif os.name == "nt":
            self._protect, self._unprotect = _dpapi_protect, _dpapi_unprotect
        else:
            self._protect, self._unprotect = (lambda data: data), (lambda data: data)
        self._lock = threading.RLock()

    def status(self) -> dict[str, Any]:
        if not self.strict:
            return {"valid": True, "type": "development", "machine_id": self.machine_id,
                    "remaining_seconds": None, "expires_at": None, "license_id": "development"}
        with self._lock:
            try:
                return self._status()
            except Exception as exc:
                return {"valid": False, "type": "invalid", "machine_id": self.machine_id,
                        "remaining_seconds": 0, "expires_at": None, "license_id": "",
                        "message": f"License check failed: {exc}"}

    def _status(self) -> dict[str, Any]:
        payload = self._read_signed_license()
        license_id = str(payload.get("license_id", ""))
        kind = payload.get("type")
        if kind == "demo":
            signed_duration = int(payload.get("duration_seconds", 0))
            if not 0 < signed_duration <= 7 * 24 * 60 * 60:
                raise LicenseError("the demo duration in the license is invalid")
            # The signed demo license grants demo access; this build sets the
            # trial term so the signed package can receive a term update
            # without changing the signing key.
            duration = DEMO_DURATION_SECONDS
            state = self._read_state()
            now = int(self.clock())
            if state is None:
                state = {"license_id": license_id, "machine_id": self.machine_id,
                         "started_at": now, "last_seen_at": now}
                self._write_state(state)
            if state.get("license_id") != license_id or state.get("machine_id") != self.machine_id:
                raise LicenseError("the saved demo activation does not match this license or PC")
            started_at = int(state["started_at"])
            last_seen = int(state["last_seen_at"])
            if now < last_seen - 60:
                return self._result(False, "demo", license_id, started_at + duration, 0,
                                    "The PC clock moved backwards after demo activation.")
            effective_now = max(now, last_seen)
            expires_at = started_at + duration
            remaining = max(0, expires_at - effective_now)
            if effective_now >= expires_at:
                return self._result(False, "demo", license_id, expires_at, 0,
                                    "The 7-day demo period has expired.")
            if effective_now - last_seen >= 15:
                state["last_seen_at"] = effective_now
                self._write_state(state)
            return self._result(True, "demo", license_id, expires_at, remaining, "")

        if kind == "paid":
            if str(payload.get("machine_id", "")).upper() != self.machine_id:
                return self._result(False, "paid", license_id, None, 0,
                                    "This paid license was issued for a different PC.")
            expires_at = payload.get("expires_at")
            if expires_at is None:
                return self._result(True, "paid", license_id, None, None, "")
            expires_at = int(expires_at)
            remaining = max(0, expires_at - int(self.clock()))
            return self._result(remaining > 0, "paid", license_id, expires_at, remaining,
                                "The paid license has expired." if remaining <= 0 else "")
        raise LicenseError("unsupported license type")

    def _result(self, valid: bool, kind: str, license_id: str,
                expires_at: int | None, remaining: int | None, message: str) -> dict[str, Any]:
        return {"valid": valid, "type": kind, "license_id": license_id,
                "machine_id": self.machine_id, "expires_at": expires_at,
                "remaining_seconds": remaining, "message": message}

    def _read_signed_license(self) -> dict[str, Any]:
        try:
            envelope = json.loads(self.license_path.read_text(encoding="utf-8"))
            payload_bytes = base64.b64decode(envelope["payload"], validate=True)
            signature = base64.b64decode(envelope["signature"], validate=True)
            public_key = serialization.load_pem_public_key(self.public_key_path.read_bytes())
            if not isinstance(public_key, Ed25519PublicKey):
                raise LicenseError("the installed verification key is not Ed25519")
            public_key.verify(signature, payload_bytes)
            payload = json.loads(payload_bytes.decode("ascii"))
        except InvalidSignature as exc:
            raise LicenseError("the license signature is invalid") from exc
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise LicenseError(f"could not read TransCore.license ({exc})") from exc
        if payload.get("product") != PRODUCT or not payload.get("license_id"):
            raise LicenseError("the license is for another product or is incomplete")
        return payload

    def _read_state(self) -> dict[str, Any] | None:
        blobs: list[bytes] = []
        if self.state_path.exists():
            blobs.append(self.state_path.read_bytes())
        registry_blob = _read_registry_state()
        if registry_blob:
            blobs.append(registry_blob)
        if not blobs:
            return None
        states = []
        errors = []
        for blob in blobs:
            try:
                states.append(json.loads(self._unprotect(blob).decode("utf-8")))
            except Exception as exc:
                errors.append(exc)
        if not states:
            raise LicenseError("saved demo activation is unreadable; contact TransCore") from errors[0]
        state = dict(states[0])
        for other in states[1:]:
            if (other.get("license_id") != state.get("license_id")
                    or other.get("machine_id") != state.get("machine_id")):
                raise LicenseError("saved demo activation records do not match")
            state["started_at"] = min(int(state["started_at"]), int(other["started_at"]))
            state["last_seen_at"] = max(int(state["last_seen_at"]), int(other["last_seen_at"]))
        return state

    def _write_state(self, state: dict[str, Any]) -> None:
        protected = self._protect(json.dumps(state, sort_keys=True).encode("utf-8"))
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.state_path.with_suffix(".tmp")
        temporary.write_bytes(protected)
        os.replace(temporary, self.state_path)
        _write_registry_state(protected)


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(data: bytes, protect: bool) -> bytes:
    if os.name != "nt":
        return data
    source_buffer = ctypes.create_string_buffer(data)
    source = _DataBlob(len(data), ctypes.cast(source_buffer, ctypes.POINTER(ctypes.c_ubyte)))
    output = _DataBlob()
    crypt32 = ctypes.windll.crypt32
    if protect:
        ok = crypt32.CryptProtectData(ctypes.byref(source), "TransCore demo activation",
                                      None, None, None, 0, ctypes.byref(output))
    else:
        ok = crypt32.CryptUnprotectData(ctypes.byref(source), None, None, None, None,
                                        0, ctypes.byref(output))
    if not ok:
        raise OSError(ctypes.get_last_error(), "Windows DPAPI operation failed")
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(output.pbData)


def _dpapi_protect(data: bytes) -> bytes:
    return _dpapi(data, True)


def _dpapi_unprotect(data: bytes) -> bytes:
    return _dpapi(data, False)


def _read_registry_state() -> bytes | None:
    if os.name != "nt":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\TransCore") as key:
            value, _ = winreg.QueryValueEx(key, "DemoActivation")
            return bytes(value)
    except (OSError, ImportError):
        return None


def _write_registry_state(data: bytes) -> None:
    if os.name != "nt":
        return
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\TransCore") as key:
            winreg.SetValueEx(key, "DemoActivation", 0, winreg.REG_BINARY, data)
    except (OSError, ImportError):
        # The protected profile file remains the primary activation store.
        pass
