"""Pinned mTLS v0.8 desktop client. No credentials are written to source or state.

This is separate from the v0.7 session protocol. No automatic retry, controller
claim acceptance or capability/epoch repair occurs after an ambiguous response.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
from pathlib import Path
import re
import socket
import ssl
import threading
import time
import uuid
from urllib.parse import urlsplit

LIMIT = 65536
NATIVE_COMMANDS = frozenset(
    {"CMD_RUN", "CMD_STEP", "CMD_PAUSE", "CMD_ABORT", "CMD_CLOSE"}
)
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")


class SpellServerError(RuntimeError):
    def __init__(self, status, code):
        self.status, self.code = status, code
        super().__init__(f"SPELL server: {status} {code}")


def identifier(value):
    if not isinstance(value, str) or IDENTIFIER.fullmatch(value) is None:
        raise ValueError("Invalid server identifier")
    return value


def decode(raw):
    if len(raw) > LIMIT:
        raise SpellServerError(503, "response_too_large")

    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate field")
            result[key] = value
        return result

    def reject(_):
        raise ValueError("Non-finite JSON")

    try:
        result = json.loads(raw, object_pairs_hook=pairs, parse_constant=reject)
        pending = [(result, 0)]
        while pending:
            item, depth = pending.pop()
            if depth > 16:
                raise ValueError("JSON nesting limit")
            if isinstance(item, (list, dict)):
                pending.extend(
                    (v, depth + 1)
                    for v in (item.values() if isinstance(item, dict) else item)
                )
        return result
    except (ValueError, UnicodeError, RecursionError) as error:
        raise SpellServerError(503, "invalid_response") from error


class SpellServerClient:
    """One configured endpoint and one certificate identity; thread-safe I/O.

    The server is authoritative. A client can control several executions with
    independent proofs; no session-wide ownership or automatic epoch restamp.
    """

    def __init__(self, *, url, fingerprint, ca, certificate, key):
        target = urlsplit(url)
        if (
            target.scheme != "https"
            or not target.hostname
            or target.username
            or target.password
            or target.path not in ("", "/")
            or target.query
            or target.fragment
        ):
            raise ValueError("Use an HTTPS gateway origin")
        if not isinstance(fingerprint, str) or not re.fullmatch(
            r"[0-9a-f]{64}", fingerprint
        ):
            raise ValueError("Use the gateway certificate SHA-256")
        self.host, self.port, self.fingerprint = (
            target.hostname,
            target.port or 443,
            fingerprint,
        )
        self.tls = ssl.create_default_context(cafile=str(ca))
        self.tls.minimum_version = ssl.TLSVersion.TLSv1_3
        self.tls.load_cert_chain(str(certificate), str(key))
        self._lock = threading.RLock()
        self._controllers = {}
        self._leases = {}
        self._lease_stop = threading.Event()
        self._lease_thread = None

    @classmethod
    def from_config(cls, path):
        path = Path(path).resolve()
        config = decode(path.read_bytes())
        if type(config) is not dict or set(config) != {
            "url",
            "fingerprint",
            "ca",
            "certificate",
            "key",
        }:
            raise ValueError("Invalid SPELL client configuration")
        for name in ("ca", "certificate", "key"):
            config[name] = str((path.parent / config[name]).resolve())
        return cls(**config)

    def request(self, method, path, body=None, *, key=None):
        if method not in ("GET", "POST") or not re.fullmatch(
            r"/v1/(?:health|contexts(?:/[A-Za-z0-9_.:-]+/(?:health|snapshot|blackboard|procedures|executions|events|authority|commands|portal))?)",
            path,
        ):
            raise ValueError("Unconfigured server route")
        raw = (
            None
            if body is None
            else json.dumps(body, allow_nan=False, separators=(",", ":")).encode()
        )
        if raw is not None and len(raw) > LIMIT:
            raise ValueError("Request exceeds its bound")
        headers = {} if raw is None else {"Content-Type": "application/json"}
        if key is not None:
            headers["Idempotency-Key"] = identifier(key)
        connection = http.client.HTTPSConnection(
            self.host, self.port, context=self.tls, timeout=2
        )
        watchdog = None
        try:
            connection.connect()
            wire = connection.sock

            def expire():
                try:
                    wire.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            watchdog = threading.Timer(5, expire)
            watchdog.daemon = True
            watchdog.start()
            peer = hashlib.sha256(wire.getpeercert(binary_form=True)).hexdigest()
            if peer != self.fingerprint:
                raise SpellServerError(503, "gateway_identity_unavailable")
            connection.request(method, path, raw, headers)
            response = connection.getresponse()
            result = decode(response.read(LIMIT + 1))
            if response.status != 200:
                # Never expose server-controlled errors, paths or secrets.
                raise SpellServerError(response.status, "request_denied")
            if (
                type(result) is not dict
                or result.get("schema") != "openbexi.listener/1"
            ):
                raise SpellServerError(503, "invalid_protocol")
            return result
        except (OSError, http.client.HTTPException) as error:
            raise SpellServerError(503, "gateway_unavailable") from error
        finally:
            if watchdog:
                watchdog.cancel()
            connection.close()

    def contexts(self):
        return self.request("GET", "/v1/contexts")["contexts"]

    def read(self, context, resource):
        identifier(context)
        if resource not in (
            "health",
            "snapshot",
            "blackboard",
            "procedures",
            "executions",
        ):
            raise ValueError("Unknown resource")
        return self.request("GET", f"/v1/contexts/{context}/{resource}")["result"]

    def events(self, context, *, after_sequence=0, limit=32):
        """Certificate-scoped read-only monitoring replay, not a control channel."""
        identifier(context)
        if type(after_sequence) is not int or not 0 <= after_sequence < 2**63:
            raise ValueError("Invalid monitoring cursor")
        if type(limit) is not int or not 1 <= limit <= 32:
            raise ValueError("Invalid monitoring page size")
        page = self.request(
            "POST",
            f"/v1/contexts/{context}/events",
            {"after_sequence": after_sequence, "limit": limit},
        )["result"]
        required = {
            "context_id",
            "after_sequence",
            "next_sequence",
            "latest_sequence",
            "has_more",
            "events",
            "runtime_enabled",
        }
        if type(page) is not dict or set(page) != required:
            raise SpellServerError(503, "invalid_monitoring_response")
        cursor = page["next_sequence"]
        latest = page["latest_sequence"]
        if (
            page["context_id"] != context
            or page["after_sequence"] != after_sequence
            or type(cursor) is not int
            or type(latest) is not int
            or cursor < after_sequence
            or latest < 0
            or type(page["has_more"]) is not bool
            or page["runtime_enabled"] is not False
            or type(page["events"]) is not list
            or len(page["events"]) > limit
        ):
            raise SpellServerError(503, "invalid_monitoring_response")
        allowed = {
            "EXECUTION_RESERVED",
            "CONTROLLER_REBOUND",
            "CONTROL_CLAIM_REQUESTED",
            "CONTROL_CLAIM_REJECTED",
            "CONTROL_CLAIM_ACCEPTED",
            "CONTROL_OWNER_CHANGED",
            "CONTROL_CLAIM_CANCELLED",
            "CONTROL_TRANSFER_BLOCKED",
            "CONTROL_CONNECTION_CLOSED",
            "CONTROL_TRANSFER_PAUSE_REQUESTED",
            "CONTROL_TRANSFER_PAUSE_UNPROVEN",
            "NATIVE_PROMPT_REGISTERED",
            "NATIVE_PROMPT_CLOSED",
            "OWNER_COMMAND_ADMITTED",
            "NATIVE_ROOT_RESULT_OBSERVED",
        }
        previous = after_sequence
        for event in page["events"]:
            if (
                type(event) is not dict
                or not set(event) <= {"sequence", "type", "execution_id"}
                or not {"sequence", "type"} <= set(event)
            ):
                raise SpellServerError(503, "invalid_monitoring_response")
            sequence = event["sequence"]
            if (
                type(sequence) is not int
                or not previous < sequence <= latest
                or event["type"] not in allowed
            ):
                raise SpellServerError(503, "invalid_monitoring_response")
            previous = sequence
            if "execution_id" in event:
                import uuid

                try:
                    execution = uuid.UUID(event["execution_id"])
                    if str(execution) != event["execution_id"]:
                        raise ValueError("noncanonical execution")
                except (TypeError, ValueError, AttributeError) as error:
                    raise SpellServerError(
                        503, "invalid_monitoring_response"
                    ) from error
        if page["has_more"] and (not page["events"] or cursor != previous):
            raise SpellServerError(503, "invalid_monitoring_response")
        if cursor < previous:
            raise SpellServerError(503, "invalid_monitoring_response")
        return page

    def authority(self, context, method, payload, *, key):
        identifier(context)
        if method not in (
            "session.open",
            "session.close",
            "session.heartbeat",
            "execution.reserve",
            "execution.prepare",
            "execution.launch_status",
            "execution.launch",
            "execution.prompt.view",
            "execution.prompt.reply",
            "execution.rebind",
            "execution.claim",
            "execution.decide",
            "execution.cancel",
        ):
            raise ValueError("Unknown authority operation")
        result = self.request(
            "POST",
            f"/v1/contexts/{context}/authority",
            {"method": method, "payload": payload},
            key=key,
        )["result"]
        if method == "session.open" and "lease_seconds" in result:
            self._start_lease(context, result)
        elif method == "session.close":
            with self._lock:
                self._drop_lease(context, payload["connection_id"])
        return result

    @staticmethod
    def _lease_receipt(result):
        seconds, nonce = result.get("lease_seconds"), result.get("heartbeat_nonce")
        if (
            type(seconds) is not int
            or not 5 <= seconds <= 300
            or not isinstance(nonce, str)
            or re.fullmatch("[0-9a-f]{64}", nonce) is None
        ):
            raise SpellServerError(503, "invalid_heartbeat_receipt")
        return seconds, nonce

    def _start_lease(self, context, result):
        seconds, nonce = self._lease_receipt(result)
        connection = result["connection_id"]
        try:
            if str(uuid.UUID(connection)) != connection:
                raise ValueError("Noncanonical connection")
        except (TypeError, ValueError, AttributeError) as error:
            raise SpellServerError(503, "invalid_heartbeat_receipt") from error
        with self._lock:
            if not hasattr(self, "_leases"):
                self._leases = {}
                self._lease_stop = threading.Event()
                self._lease_thread = None
            if len(self._leases) >= 128:
                raise SpellServerError(503, "client_lease_capacity")
            self._leases[(context, connection)] = dict(
                nonce=nonce,
                due=time.monotonic() + seconds / 3,
            )
            if self._lease_thread is None or not self._lease_thread.is_alive():
                self._lease_stop = threading.Event()
                self._lease_thread = threading.Thread(
                    target=self._heartbeat_loop,
                    args=(self._lease_stop,),
                    name="spell-controller-heartbeat",
                    daemon=True,
                )
                self._lease_thread.start()

    def _drop_lease(self, context, connection):
        getattr(self, "_leases", {}).pop((context, connection), None)
        for identity, proof in list(self._controllers.items()):
            if identity[0] == context and proof["connection_id"] == connection:
                self._controllers.pop(identity, None)

    def _heartbeat_once(self, now):
        with self._lock:
            pending = [
                (identity, lease)
                for identity, lease in self._leases.items()
                if lease["due"] <= now
            ]
        for (context, connection), lease in pending:
            with self._lock:
                if self._leases.get((context, connection)) is not lease:
                    continue
            try:
                # A fresh TLS connection carries one challenge. Neither a lost
                # response nor a rejected challenge is retried or reconstructed.
                result = self.authority(
                    context,
                    "session.heartbeat",
                    {"connection_id": connection, "heartbeat_nonce": lease["nonce"]},
                    key=str(uuid.uuid4()),
                )
                seconds, nonce = self._lease_receipt(result)
                with self._lock:
                    if self._leases.get((context, connection)) is lease:
                        self._leases[(context, connection)] = dict(
                            nonce=nonce, due=time.monotonic() + seconds / 3
                        )
            except Exception:
                with self._lock:
                    if self._leases.get((context, connection)) is lease:
                        self._drop_lease(context, connection)

    def _heartbeat_loop(self, stop):
        while not stop.wait(0.1):
            self._heartbeat_once(time.monotonic())

    def remember_controller(self, context, result):
        """Store only an explicitly delivered proof; never reconstruct one from a list."""
        if result.get("rebind_pending") is True:
            with self._lock:
                self._controllers.pop((identifier(context), result["id"]), None)
            return False
        if "capability" not in result:
            return False
        proof = {
            "execution_id": result["id"],
            "connection_id": result["connection_id"],
            "expected_epoch": result["epoch"],
            "connection_generation": result["connection_generation"],
            "capability": result["capability"],
        }
        with self._lock:
            self._controllers[(identifier(context), result["id"])] = proof
        return True

    def has_controller(self, context, execution):
        with self._lock:
            return (context, execution) in self._controllers

    def launch(self, context, execution, *, key, cancelled=None):
        """Start one reserved native worker paused, using the original owner proof."""
        identity = (identifier(context), identifier(execution))
        cancel = cancelled if cancelled is not None else threading.Event()
        with self._lock:
            original = self._controllers.get(identity)
            if original is None:
                raise SpellServerError(403, "controller_proof_required")
            proof = dict(original)
        if cancel.is_set():
            raise SpellServerError(409, "launch_cancelled")
        prepared = self.authority(context, "execution.prepare", proof, key=key)
        if prepared != {"preparation_id": key}:
            raise SpellServerError(503, "invalid_launch_preparation")
        # Only repeat the read-only readiness query. A response loss at either
        # mutation exits immediately. Heartbeats continue on their own thread.
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline and not cancel.is_set():
            status = self.authority(context, "execution.launch_status", proof, key=key)
            if (
                status == {"preparation_id": key, "ready": True}
                and type(status.get("ready")) is bool
            ):
                break
            if (
                status != {"preparation_id": key, "ready": False}
                or type(status.get("ready")) is not bool
            ):
                raise SpellServerError(503, "invalid_launch_readiness")
            cancel.wait(0.25)
        else:
            raise SpellServerError(
                409,
                "launch_cancelled" if cancel.is_set() else "worker_preflight_timeout",
            )
        with self._lock:
            if cancel.is_set() or self._controllers.get(identity) != proof:
                raise SpellServerError(409, "launch_controller_changed")
        receipt = self.authority(context, "execution.launch", proof, key=key)
        if (
            type(receipt) is not dict
            or set(receipt) != {"execution_id", "request_id", "state"}
            or receipt["execution_id"] != execution
            or receipt["state"] != "ADMITTED"
        ):
            raise SpellServerError(503, "invalid_launch_receipt")
        try:
            if str(uuid.UUID(receipt["request_id"])) != receipt["request_id"]:
                raise ValueError
        except (AttributeError, TypeError, ValueError) as error:
            raise SpellServerError(503, "invalid_launch_receipt") from error
        return receipt

    def prompt(self, context, execution, *, key, reply=None):
        with self._lock:
            proof = self._controllers.get((context, execution))
            if proof is None:
                raise SpellServerError(403, "controller_proof_required")
            if reply is None:
                result = self.authority(
                    context, "execution.prompt.view", dict(proof), key=key
                )
                prompt = result.get("prompt")
                if set(result) != {"prompt"} or (
                    prompt is not None
                    and (
                        type(prompt) is not dict
                        or set(prompt)
                        != {
                            "prompt_id",
                            "target_admission_id",
                            "definition_sha256",
                            "text",
                            "choices",
                        }
                        or not all(
                            isinstance(prompt[k], str)
                            for k in ("prompt_id", "definition_sha256", "text")
                        )
                        or not re.fullmatch("[0-9a-f]{64}", prompt["definition_sha256"])
                        or (
                            prompt["target_admission_id"] is not None
                            and not isinstance(prompt["target_admission_id"], str)
                        )
                        or type(prompt["choices"]) is not list
                        or len(prompt["choices"]) > 64
                        or not all(
                            isinstance(choice, str) for choice in prompt["choices"]
                        )
                    )
                ):
                    raise SpellServerError(503, "invalid_prompt_receipt")
                return prompt
            if set(reply) != {
                "prompt_id",
                "target_admission_id",
                "definition_sha256",
                "action",
                "answer",
            }:
                raise ValueError("Invalid native prompt reply")
            return self.authority(
                context, "execution.prompt.reply", {**proof, **reply}, key=key
            )

    def command(self, context, execution, command, *, key, target_admission_id=None):
        """Send one intent using the original delivered controller proof.

        No retry or list-derived epoch repair follows response loss. Queue
        admission is not a claim that the native operation has completed.
        """
        identifier(context)
        identifier(execution)
        if command not in NATIVE_COMMANDS:
            raise ValueError("Unknown native command")
        if target_admission_id is not None:
            identifier(target_admission_id)
        with self._lock:
            proof = self._controllers.get((context, execution))
            if proof is None:
                raise SpellServerError(403, "controller_proof_required")
            return self.request(
                "POST",
                f"/v1/contexts/{context}/commands",
                dict(proof, command=command, target_admission_id=target_admission_id),
                key=key,
            )["result"]

    def decide(self, context, execution, claim, decision, *, key):
        if decision not in ("accept", "reject"):
            raise ValueError("Explicit accept or reject required")
        with self._lock:
            proof = dict(self._controllers[(context, execution)])
            result = self.authority(
                context,
                "execution.decide",
                {**proof, "claim_id": claim, "decision": decision},
                key=key,
            )
            if result.get("state") in ("ACCEPTED", "BLOCKED", "REQUESTED", "PAUSING"):
                self._controllers.pop((context, execution), None)
            return result

    def forget(self):
        with self._lock:
            self._controllers.clear()
            getattr(self, "_leases", {}).clear()
            stop = getattr(self, "_lease_stop", None)
            if stop is not None:
                stop.set()
            # Detach can leave one in-flight heartbeat, bounded by the transport
            # deadline. It cannot schedule another or reconstruct a proof.
            self._lease_thread = None


def main():
    parser = argparse.ArgumentParser(
        description="Read the authenticated SPELL v0.8 server"
    )
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--context")
    parser.add_argument(
        "--resource", choices=("health", "procedures", "executions"), default="health"
    )
    args = parser.parse_args()
    client = SpellServerClient.from_config(args.config)
    result = (
        client.read(args.context, args.resource) if args.context else client.contexts()
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
