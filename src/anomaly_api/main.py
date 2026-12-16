"""HTTP layer: FastAPI application exposing the detectors."""

from __future__ import annotations

import os
from importlib.metadata import PackageNotFoundError, version
from typing import Annotated

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from anomaly_api.detector import DEFAULT_THRESHOLDS, Method, detect


def _package_version() -> str:
    try:
        return version("anomaly-api")
    except PackageNotFoundError:  # pragma: no cover - only when running from a raw checkout
        return "0.0.0"


APP_VERSION = _package_version()

app = FastAPI(
    title="Anomaly API",
    version=APP_VERSION,
    summary="Detect outliers in numeric series (z-score or robust MAD).",
)


class DetectRequest(BaseModel):
    values: Annotated[list[float], Field(min_length=2, max_length=100_000)]
    method: Method = Method.MAD
    threshold: Annotated[float | None, Field(gt=0)] = None


class AnomalyOut(BaseModel):
    index: int
    value: float
    score: float


class DetectResponse(BaseModel):
    method: Method
    threshold: float
    count: int
    anomalies: list[AnomalyOut]


class Health(BaseModel):
    status: str


class VersionInfo(BaseModel):
    version: str
    commit: str


@app.get("/health", tags=["ops"])
def health() -> Health:
    """Liveness/readiness probe used by Docker and Kubernetes."""
    return Health(status="ok")


@app.get("/version", tags=["ops"])
def version_info() -> VersionInfo:
    """Which build is running: lets the pipeline check it deployed the right artifact."""
    return VersionInfo(version=APP_VERSION, commit=os.environ.get("GIT_SHA", "unknown"))


@app.post("/v1/anomalies", tags=["detection"])
def find_anomalies(request: DetectRequest) -> DetectResponse:
    threshold = request.threshold or DEFAULT_THRESHOLDS[request.method]
    try:
        found = detect(request.values, request.method, threshold)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return DetectResponse(
        method=request.method,
        threshold=threshold,
        count=len(found),
        anomalies=[AnomalyOut(index=a.index, value=a.value, score=a.score) for a in found],
    )
