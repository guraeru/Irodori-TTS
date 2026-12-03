"""Lazy runtime pool for the bridge.

Voices that share the same checkpoint / codec / precision reuse one
``InferenceRuntime``. Switching between such voices never reloads the model.
A voice that needs a different configuration gets its own runtime, loaded once
in a background thread on first use.
"""

from __future__ import annotations

import threading
import time

from irodori_tts.inference_runtime import (
    InferenceRuntime,
    RuntimeKey,
    download_hf_checkpoint,
)

from .voice import VoiceProfile


def runtime_key_for(profile: VoiceProfile) -> RuntimeKey:
    gen = profile.generation
    return RuntimeKey(
        checkpoint=download_hf_checkpoint(str(profile.model["hf_checkpoint"])),
        model_device="cuda",
        codec_repo=str(profile.model.get("codec_repo", "Aratako/Semantic-DACVAE-Japanese-32dim")),
        model_precision=str(gen.get("model_precision", "fp32")),
        codec_device="cuda",
        codec_precision=str(gen.get("codec_precision", "fp32")),
    )


class RuntimePool:
    def __init__(self, logger) -> None:
        self._logger = logger
        self._runtimes: dict[RuntimeKey, InferenceRuntime] = {}
        self._loading: set[RuntimeKey] = set()
        self._errors: dict[RuntimeKey, str] = {}
        self._lock = threading.Lock()

    def get(self, key: RuntimeKey) -> InferenceRuntime | None:
        with self._lock:
            return self._runtimes.get(key)

    def status(self, key: RuntimeKey) -> tuple[str, str | None]:
        with self._lock:
            if key in self._runtimes:
                return "ready", None
            if key in self._loading:
                return "loading", None
            if key in self._errors:
                return "error", self._errors[key]
            return "idle", None

    def request_load(self, key: RuntimeKey, label: str = "") -> None:
        """Start a background load unless the runtime is ready or already loading."""
        with self._lock:
            if key in self._runtimes or key in self._loading:
                return
            self._loading.add(key)
            self._errors.pop(key, None)
        suffix = f" ({label})" if label else ""
        thread = threading.Thread(
            target=self._load,
            args=(key, suffix),
            name=f"runtime-loader{suffix}",
            daemon=True,
        )
        thread.start()

    def _load(self, key: RuntimeKey, suffix: str) -> None:
        started = time.perf_counter()
        try:
            runtime = InferenceRuntime.from_key(key)
        except Exception as exc:  # noqa: BLE001
            message = f"{type(exc).__name__}: {exc}"
            with self._lock:
                self._errors[key] = message
                self._loading.discard(key)
            self._logger.exception("runtime load failed%s", suffix)
            return
        with self._lock:
            self._runtimes[key] = runtime
            self._loading.discard(key)
        self._logger.info("runtime ready%s in %.1fs", suffix, time.perf_counter() - started)