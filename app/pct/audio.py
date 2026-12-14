"""Reading and writing audio. Only local files are read, and only audio is kept."""

from __future__ import annotations

import io
import os
from pathlib import Path

import av
import numpy as np

SR = 16000

# Container formats the app will open. Playlists and other formats that can
# point at other files or web addresses (hls, concat, ...) are refused.
ALLOWED_FORMATS = {
    "mov", "mp4", "m4a", "3gp", "3g2", "mj2", "mp3", "wav", "flac", "ogg", "matroska", "webm",
    "asf", "aac", "aiff", "caf", "amr", "w64", "opus", "ipod", "wv",
}
OPEN_OPTIONS = {"protocol_whitelist": "file,pipe"}
SUPPORTED_EXTENSIONS = (".m4a", ".mp3", ".mp4", ".wav", ".wma", ".aac", ".flac", ".ogg", ".opus",
                        ".webm", ".mkv", ".mov", ".3gp", ".aiff", ".aif", ".caf", ".amr")


class AudioError(Exception):
    pass


def _open(src):
    if isinstance(src, (str, Path)):
        p = Path(src)
        if "://" in str(src) or not p.is_file():
            raise AudioError("Choose a recording saved on this computer.")
        src = str(p)
    try:
        c = av.open(src, mode="r", options=OPEN_OPTIONS)
    except Exception as e:  # PyAV raises many different error types
        raise AudioError("This file could not be opened as a recording.") from e
    names = set((c.format.name or "").split(","))
    if not names & ALLOWED_FORMATS:
        c.close()
        raise AudioError(f"This kind of file ({c.format.name}) is not supported.")
    if not c.streams.audio:
        c.close()
        raise AudioError("This file has no sound in it.")
    return c


def probe(path) -> dict:
    """Basic facts about a recording, without decoding it."""
    c = _open(path)
    try:
        a = c.streams.audio[0]
        dur = None
        if c.duration:
            dur = c.duration / 1_000_000
        elif a.duration and a.time_base:
            dur = float(a.duration * a.time_base)
        return {
            "duration": dur or 0.0,
            "has_video": bool(c.streams.video),
            "format": c.format.name,
            "channels": a.channels if hasattr(a, "channels") else (a.codec_context.channels if a.codec_context else 1),
            "sample_rate": a.rate or 0,
            "size": os.path.getsize(path) if isinstance(path, (str, Path)) else 0,
        }
    finally:
        c.close()


def decode(src, progress=None, cancel=None) -> np.ndarray:
    """Decode any supported recording to 16 kHz mono float32."""
    c = _open(src)
    try:
        stream = c.streams.audio[0]
        stream.thread_type = "AUTO"
        total = (c.duration / 1_000_000) if c.duration else 0.0
        resampler = av.AudioResampler(format="flt", layout="mono", rate=SR)
        parts = []
        for frame in c.decode(stream):
            t = frame.time
            frame.pts = None
            for out in resampler.resample(frame):
                parts.append(out.to_ndarray().reshape(-1))
            if progress and t is not None and total:
                progress(min(1.0, t / total))
            if cancel is not None and cancel.is_set():
                raise InterruptedError
        for out in resampler.resample(None):
            parts.append(out.to_ndarray().reshape(-1))
    except (InterruptedError, AudioError):
        raise
    except Exception as e:  # PyAV raises many error types for damaged files
        raise AudioError("The recording could not be read. It may be damaged.") from e
    finally:
        c.close()
    if not parts:
        raise AudioError("The recording is empty.")
    x = np.concatenate(parts).astype(np.float32, copy=False)
    return np.clip(x, -1.0, 1.0)


def encode_flac(pcm: np.ndarray) -> bytes:
    """Lossless 16 kHz mono FLAC in memory (about 1.5 MB per minute)."""
    buf = io.BytesIO()
    with av.open(buf, mode="w", format="flac") as out:
        st = out.add_stream("flac", rate=SR, layout="mono")
        st.codec_context.format = "s16"
        pcm16 = (np.clip(pcm, -1, 1) * 32767).astype(np.int16)
        for i in range(0, len(pcm16), SR * 10):
            frame = av.AudioFrame.from_ndarray(pcm16[i:i + SR * 10].reshape(1, -1), format="s16", layout="mono")
            frame.sample_rate = SR
            for pkt in st.encode(frame):
                out.mux(pkt)
        for pkt in st.encode(None):
            out.mux(pkt)
    return buf.getvalue()


def decode_flac_bytes(data: bytes) -> np.ndarray:
    c = av.open(io.BytesIO(data), mode="r", format="flac")
    try:
        parts = [f.to_ndarray().reshape(-1) for f in c.decode(c.streams.audio[0])]
    finally:
        c.close()
    x = np.concatenate(parts) if parts else np.zeros(0, np.int16)
    if x.dtype == np.int16:
        return (x.astype(np.float32) / 32768.0)
    if x.dtype == np.int32:
        return (x.astype(np.float32) / 2147483648.0)
    return x.astype(np.float32)


def mix(tracks: list[np.ndarray]) -> np.ndarray:
    if len(tracks) == 1:
        return tracks[0]
    n = max(len(t) for t in tracks)
    out = np.zeros(n, np.float32)
    for t in tracks:
        out[:len(t)] += t
    peak = float(np.max(np.abs(out))) if n else 0.0
    if peak > 0.99:
        out *= 0.99 / peak
    return out


def export(pcm: np.ndarray, path, fmt: str = "mp3", bitrate: int = 64000) -> Path:
    """Write the session audio as MP3 or M4A (audio only), e.g. for ICF."""
    path = Path(path)
    codec = {"mp3": "libmp3lame", "m4a": "aac"}[fmt]
    container = {"mp3": "mp3", "m4a": "ipod"}[fmt]
    rate = 22050 if fmt == "mp3" else SR
    with av.open(str(path), mode="w", format=container) as out:
        # Passing the AAC coder explicitly matters: without it PyAV's AAC encoder can stall.
        opts = {"aac_coder": "twoloop"} if codec == "aac" else {}
        st = out.add_stream(codec, rate=rate, layout="mono", options=opts)
        st.codec_context.bit_rate = bitrate
        # AAC and MP3 encoders take fixed-size frames, so the resampler re-chunks to fit.
        resampler = av.AudioResampler(format=st.codec_context.format.name, layout="mono", rate=rate,
                                      frame_size={"aac": 1024, "libmp3lame": 1152}[codec])
        pcm16 = (np.clip(pcm, -1, 1) * 32767).astype(np.int16)
        for i in range(0, len(pcm16), SR * 10):
            frame = av.AudioFrame.from_ndarray(pcm16[i:i + SR * 10].reshape(1, -1), format="s16", layout="mono")
            frame.sample_rate = SR
            for f2 in resampler.resample(frame):
                for pkt in st.encode(f2):
                    out.mux(pkt)
        for f2 in resampler.resample(None):
            for pkt in st.encode(f2):
                out.mux(pkt)
        for pkt in st.encode(None):
            out.mux(pkt)
    return path


def estimated_size(duration_s: float, bitrate: int = 64000) -> int:
    return int(duration_s * bitrate / 8 * 1.02)
