"""S2 + S12: receipt verification trusts a key, the log is re-verified per line, '|' is refused."""
import base64
import json

import pytest
from fastapi.testclient import TestClient

import app as appmod
from slopgate.judge import JudgeAgent, ReceiptLog, trusted_public_keys, verify_receipt
from slopgate.models import Verdict, VerdictLabel

client = TestClient(appmod.app)


def _verdict(report_id="SG-1", repo_url="u", commit=None, text="r"):
    return Verdict(id=report_id, title="t", report_text=text, repo_url=repo_url, commit=commit,
                   label=VerdictLabel.UNCONFIRMED, confidence=0.0, confidence_breakdown={})


def _judge(tmp_path, seed=None, name="r.jsonl"):
    return JudgeAgent(receipt_log=ReceiptLog(tmp_path / name), signing_key_seed=seed)


# ---- S2a: trusted keys --------------------------------------------------------

def test_receipt_signed_with_an_attackers_key_fails_against_trusted_keys(tmp_path):
    broker = _judge(tmp_path, b"\x01" * 32, "broker.jsonl")
    attacker = _judge(tmp_path, b"\x02" * 32, "attacker.jsonl")
    forged = attacker.sign(_verdict(text="a forged CONFIRMED receipt")).to_dict()

    assert verify_receipt(forged)[0] is True  # self-consistent: the old, unsafe check
    ok, why = verify_receipt(forged, trusted_keys={broker.public_key_hex})
    assert ok is False and "not trusted" in why
    assert verify_receipt(forged, trusted_keys={attacker.public_key_hex})[0] is True


def test_genuine_receipt_passes_with_the_broker_key_and_empty_set_trusts_nobody(tmp_path):
    broker = _judge(tmp_path, b"\x01" * 32)
    genuine = broker.sign(_verdict()).to_dict()
    assert verify_receipt(genuine, trusted_keys={broker.public_key_hex.upper()})[0] is True
    assert verify_receipt(genuine, trusted_keys=set())[0] is False


def test_trusted_public_keys_reads_signing_key_and_env_list(monkeypatch):
    seed = b"\x07" * 32
    monkeypatch.setenv("SLOPGATE_SIGNING_KEY", base64.b64encode(seed).decode())
    monkeypatch.setenv("SLOPGATE_TRUSTED_KEYS", "AABB, ,ccdd")
    keys = trusted_public_keys()
    assert JudgeAgent(signing_key_seed=seed).public_key_hex in keys
    assert {"aabb", "ccdd"} <= keys
    monkeypatch.delenv("SLOPGATE_SIGNING_KEY")
    monkeypatch.delenv("SLOPGATE_TRUSTED_KEYS")
    assert trusted_public_keys() == set()


# ---- S2b: verify_chain checks every record ---------------------------------------

def _two_receipt_log(tmp_path):
    judge = _judge(tmp_path)
    judge.sign(_verdict("SG-1", text="first"))
    judge.sign(_verdict("SG-2", text="second"))
    return judge.receipt_log


def _edit_line(log, index, **changes):
    lines = log.path.read_text(encoding="utf-8").splitlines()
    lines[index] = json.dumps({**json.loads(lines[index]), **changes})
    log.path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_untouched_log_verifies_and_reports_head_hash_and_truncation_limit(tmp_path):
    log = _two_receipt_log(tmp_path)
    ok, note = log.verify_chain()
    assert ok, note
    assert "2 receipts" in note and "truncated" in note and log.prev_hash() in note


@pytest.mark.parametrize("field,value", [("verdict", "CONFIRMED"), ("report_hash", "0" * 64),
                                         ("repo_url", "evil")])
def test_edited_field_with_receipt_hash_kept_is_detected(tmp_path, field, value):
    log = _two_receipt_log(tmp_path)
    _edit_line(log, 0, **{field: value})
    ok, why = log.verify_chain()
    assert not ok and "line 1" in why


def test_broken_signature_in_the_log_is_detected(tmp_path):
    log = _two_receipt_log(tmp_path)
    _edit_line(log, 1, signature_hex="00" * 64)
    ok, why = log.verify_chain()
    assert not ok and "line 2" in why and "INVALID" in why


def test_garbage_line_is_reported_not_raised(tmp_path):
    log = _two_receipt_log(tmp_path)
    with log.path.open("a", encoding="utf-8") as fh:
        fh.write("{not json\n")
    assert log.verify_chain()[0] is False


def test_verify_chain_can_require_a_trusted_key(tmp_path):
    log = _two_receipt_log(tmp_path)
    assert log.verify_chain(trusted_keys={"00" * 32})[0] is False


# ---- S2c: endpoints ---------------------------------------------------------------

@pytest.fixture
def broker(tmp_path, monkeypatch):
    judge = _judge(tmp_path, b"\x05" * 32, "api.jsonl")
    monkeypatch.setattr(appmod, "_judge", judge)
    return judge


def test_pubkey_endpoint(broker):
    body = client.get("/api/v1/pubkey").json()
    assert body["algorithm"] == "Ed25519"
    assert body["public_key_hex"] == broker.public_key_hex
    assert body["note"]


def test_verify_endpoint_accepts_a_genuine_receipt(broker):
    receipt = broker.sign(_verdict()).to_dict()
    r = client.post("/api/v1/receipts/verify", json=receipt)
    assert r.status_code == 200
    assert r.json()["valid"] is True and r.json()["key_trusted"] is True


def test_verify_endpoint_rejects_a_forged_receipt(broker, tmp_path):
    forged = _judge(tmp_path, b"\x09" * 32, "x.jsonl").sign(_verdict(text="forged")).to_dict()
    body = client.post("/api/v1/receipts/verify", json=forged).json()
    assert body["valid"] is False and body["key_trusted"] is False and "not trusted" in body["reason"]


def test_verify_endpoint_detects_tampering(broker):
    receipt = broker.sign(_verdict()).to_dict()
    receipt["verdict"] = "CONFIRMED"
    body = client.post("/api/v1/receipts/verify", json=receipt).json()
    assert body["valid"] is False and body["key_trusted"] is True


def test_verify_endpoint_validates_size_and_shape(broker):
    assert client.post("/api/v1/receipts/verify", content=b"[1,2]").status_code == 422
    assert client.post("/api/v1/receipts/verify", json={"report_id": "x"}).status_code == 422
    assert client.post("/api/v1/receipts/verify", content=b"nope").status_code == 400
    big = json.dumps({"pad": "x" * 70_000})
    assert client.post("/api/v1/receipts/verify", content=big).status_code == 413


# ---- S12: '|' and control characters cannot reach the canonical string ------------------

@pytest.mark.parametrize("kwargs", [{"repo_url": "https://x/a|b"}, {"commit": "abc|def"},
                                    {"repo_url": "u\x00"}, {"report_id": "SG|1"}])
def test_sign_refuses_values_that_could_collide_in_canonical(tmp_path, kwargs):
    with pytest.raises(ValueError):
        _judge(tmp_path).sign(_verdict(**kwargs))


def test_reports_endpoint_rejects_pipe_in_repo_url_and_commit():
    base = {"report_text": "x crashes", "repo_url": "https://github.com/a/b"}
    assert client.post("/api/v1/reports", json={**base, "repo_url": "https://github.com/a/b|c"}).status_code == 422
    assert client.post("/api/v1/reports", json={**base, "commit": "abc1234|x"}).status_code == 422
