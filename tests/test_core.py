import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import io, os, sys, json, threading, tempfile, time
from pathlib import Path
import numpy as np, pytest
os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from pct import vault as V, store as S, audio as A, offline, paths

def test_vault_roundtrip(tmp_path):
    v = V.Vault(tmp_path / "Vault")
    rk = v.create("correct horse battery")
    assert len(V.normalise_recovery_key(rk)) == 30
    for size in [0, 1, 1000, V.CHUNK - 1, V.CHUNK, V.CHUNK + 1, 3 * V.CHUNK + 7]:
        data = os.urandom(size)
        v.write_bytes(tmp_path / f"f{size}.enc", data)
        assert v.read_bytes(tmp_path / f"f{size}.enc") == data
        with v.open_reader(tmp_path / f"f{size}.enc") as r:
            if size > 10:
                r.seek(size - 10); assert r.read(5) == data[size-10:size-5]
                r.seek(3); assert r.read(4) == data[3:7]
    v.lock(); 
    with pytest.raises(V.VaultError): v.read_bytes(tmp_path / "f1.enc")
    with pytest.raises(V.WrongKey): v.unlock("wrong passphrase!!")
    v.unlock("correct horse battery"); assert v.read_bytes(tmp_path / "f1000.enc")
    v.lock(); v.unlock(recovery_key=rk.lower().replace("-", " ")); assert v.unlocked
    v.change_passphrase("another good passphrase"); v.lock()
    with pytest.raises(V.WrongKey): v.unlock("correct horse battery")
    v.unlock("another good passphrase")

def test_tamper_and_truncate(tmp_path):
    v = V.Vault(tmp_path / "Vault"); v.create("correct horse battery")
    p = tmp_path / "x.enc"; data = os.urandom(3 * V.CHUNK + 5); v.write_bytes(p, data)
    raw = bytearray(p.read_bytes())
    # truncate to whole chunks: must fail (final-chunk flag)
    q = tmp_path / "t.enc"; q.write_bytes(bytes(raw[:V.HEADER_LEN + 2 * (V.CHUNK + 16)]))
    with pytest.raises(V.DamagedFile): v.read_bytes(q)
    raw[V.HEADER_LEN + 100] ^= 1; q.write_bytes(bytes(raw))
    with pytest.raises(V.DamagedFile): v.read_bytes(q)
    # swap chunks
    raw = bytearray(p.read_bytes()); s = V.CHUNK + 16; h = V.HEADER_LEN
    sw = raw[:h] + raw[h+s:h+2*s] + raw[h:h+s] + raw[h+2*s:]; q.write_bytes(bytes(sw))
    with pytest.raises(V.DamagedFile): v.read_bytes(q)

def test_weak_passphrase(tmp_path):
    v = V.Vault(tmp_path / "Vault")
    with pytest.raises(V.VaultError): v.create("short")
    assert V.passphrase_problem("aaaaaaaaaaaa")

def test_store_and_audio(tmp_path):
    v = V.Vault(tmp_path / "Vault"); v.create("correct horse battery"); st = S.Store(v)
    m = S.new_meta(label="JS 3", tracks=[{"name": "mix"}]); st.create(m)
    x = A.decode(str(_paths.DATA / "en_dialogue.m4a"))
    assert abs(len(x) / 16000 - 100.5) < 0.2
    st.write_audio(m["id"], "mix", x); y = st.read_audio(m["id"], "mix")
    assert len(y) == len(x) and np.max(np.abs(y - x)) < 2e-4
    assert st.list_sessions()[0]["label"] == "JS 3"
    st.save_transcript(m["id"], {"segments": [{"text": "Καλησπέρα"}]})
    assert st.load_transcript(m["id"])["segments"][0]["text"] == "Καλησπέρα"
    out = tmp_path / "rec.mp3"; A.export(x, out, "mp3"); i = A.probe(out); assert abs(i["duration"] - 100.5) < 0.5 and not i["has_video"]
    out2 = tmp_path / "rec.m4a"; A.export(x, out2, "m4a"); i2 = A.probe(out2); assert abs(i2["duration"] - 100.5) < 0.5
    # retention: make it old
    m["created"] = "2020-01-01T00:00:00+00:00"; st.save_meta(m)
    r = st.purge_expired({"retention_audio_days": 30, "retention_transcript_days": 0})
    assert r == {"recordings": 1, "sessions": 0} and not st.has_audio(st.load_meta(m["id"]))
    r = st.purge_expired({"retention_audio_days": 30, "retention_transcript_days": 365})
    assert r["sessions"] == 1 and st.list_sessions() == []

def test_refuse_playlists(tmp_path):
    pl = tmp_path / "evil.m4a"; pl.write_text("#EXTM3U\n#EXT-X-TARGETDURATION:10\n#EXTINF:10,\nhttp://example.com/a.ts\n#EXT-X-ENDLIST\n")
    with pytest.raises(A.AudioError): A.decode(pl)
    cc = tmp_path / "c.mp3"; cc.write_text("ffconcat version 1.0\nfile 'http://example.com/a.mp3'\n")
    with pytest.raises(A.AudioError): A.decode(cc)
    with pytest.raises(A.AudioError): A.decode("http://example.com/a.mp3")

def test_offline_guard():
    import socket, urllib.request
    offline.enable()
    r = offline.self_test(); assert r["all_blocked"], r
    with pytest.raises(OSError): urllib.request.urlopen("https://example.com", timeout=3)
    # loopback still works
    a, b = socket.socketpair(); a.sendall(b"hi"); assert b.recv(2) == b"hi"
    srv = socket.socket(); srv.bind(("0.0.0.0", 0)); assert srv.getsockname()[0] == "127.0.0.1"; srv.close()

def test_cloud_detection(monkeypatch, tmp_path):
    monkeypatch.setenv("OneDrive", str(tmp_path / "OneDrive"))
    assert paths.cloud_sync_provider(tmp_path / "OneDrive" / "Documents" / "x.docx") == "OneDrive"
    assert paths.cloud_sync_provider(tmp_path / "OneDrive - Citium Ltd" / "a") == "OneDrive"
    assert paths.cloud_sync_provider(tmp_path / "Dropbox" / "a") == "Dropbox"
    assert paths.cloud_sync_provider(tmp_path / "Documents" / "a") is None
