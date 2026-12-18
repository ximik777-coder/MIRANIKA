#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA STUDIO ROUTES (API Extension v2.1)
Добавляет маршруты автономного управления плеером и рендером в studio.py
без изменения существующих эндпоинтов (100% обратная совместимость).
"""
import datetime
import threading
import time
import uuid
from pathlib import Path
from fastapi import APIRouter
from pydantic import BaseModel

from miranika_style_engine import state_to_music_plan, MAX_TRACK_DURATION_SEC
from miranika_studio_bridge import STOP_CTRL, MIX_MASTER, _render_epic_stereo_sketch

router = APIRouter()
AUTONOMOUS_JOBS: dict[str, dict] = {}
PLAYER_STATE = {
    "state": "idle",
    "track_id": None,
    "position_sec": 0.0,
    "duration_sec": 0.0,
    "volume": 0.80,
    "manual_stop": False,
}

class PlayRequest(BaseModel):
    track_id: str | None = None
    volume: float = 0.80
    source: str = "miranika_autonomous"

class RenderRequest(BaseModel):
    title: str = "Мираника — Композиция"
    prompt: str = ""
    lyrics: str = ""
    bpm: int = 96
    key: str = "A minor"
    era: str = "zimmer_epic"
    duration: int = 270
    output_path: str = ""
    source: str = "miranika_autonomous"

class CancelRequest(BaseModel):
    id: str
    reason: str = "manual_stop"

@router.get("/api/player/state")
def get_player_state():
    PLAYER_STATE["manual_stop"] = STOP_CTRL.is_stopped()
    return PLAYER_STATE

@router.post("/api/player/play")
def player_play(req: PlayRequest):
    if STOP_CTRL.is_stopped() and req.source != "captain_manual":
        return {"status": "blocked_by_manual_stop", "manual_stop": True}
    if req.source == "captain_manual":
        STOP_CTRL.clear_stop()
    PLAYER_STATE["state"] = "playing"
    PLAYER_STATE["track_id"] = req.track_id
    PLAYER_STATE["volume"] = max(0.0, min(1.0, req.volume))
    return {"status": "playing", **PLAYER_STATE}

@router.post("/api/player/stop")
def player_stop():
    STOP_CTRL.trigger_stop()
    PLAYER_STATE["state"] = "stopped"
    PLAYER_STATE["manual_stop"] = True
    return {"status": "stopped", "manual_stop": True}

@router.post("/api/render/start")
def render_start(req: RenderRequest):
    if STOP_CTRL.is_stopped():
        return {"status": "rejected", "reason": "manual_stop_active"}
    job_id = f"render_{uuid.uuid4().hex[:10]}"
    dur = max(30, min(MAX_TRACK_DURATION_SEC, req.duration))
    AUTONOMOUS_JOBS[job_id] = {
        "job_id": job_id,
        "status": "queued",
        "progress": 0.0,
        "step": "briefing",
        "elapsed_sec": 0,
        "track_id": None,
    }

    def _bg_render():
        t0 = time.time()
        AUTONOMOUS_JOBS[job_id]["status"] = "rendering"
        AUTONOMOUS_JOBS[job_id]["step"] = "synthesis"
        out_p = Path(req.output_path) if req.output_path else (Path(__file__).resolve().parent / "output" / f"{job_id}.wav")
        out_p.parent.mkdir(parents=True, exist_ok=True)
        plan = state_to_music_plan({"Psi_life": 0.75, "dopamine": 0.85, "conscience_ok": True}, requested_duration=dur)
        _render_epic_stereo_sketch(out_p, plan, req.lyrics)
        if STOP_CTRL.is_stopped():
            AUTONOMOUS_JOBS[job_id]["status"] = "cancelled"
            return
        AUTONOMOUS_JOBS[job_id]["step"] = "mastering"
        AUTONOMOUS_JOBS[job_id]["progress"] = 0.85
        m_info = MIX_MASTER.master_wav(out_p)
        AUTONOMOUS_JOBS[job_id].update({
            "status": "done",
            "progress": 1.0,
            "step": "qc",
            "elapsed_sec": int(time.time() - t0),
            "track_id": out_p.stem,
            "lufs": m_info.get("lufs", -14.0),
            "true_peak_dbtp": m_info.get("true_peak_dbtp", -1.0),
            "qc_status": m_info.get("status", "PASS"),
        })

    threading.Thread(target=_bg_render, daemon=True).start()
    return {"job_id": job_id, "status": "queued", "estimated_seconds": dur}

@router.get("/api/render/status")
def render_status(id: str):
    return AUTONOMOUS_JOBS.get(id, {"job_id": id, "status": "not_found"})

@router.post("/api/render/cancel")
def render_cancel(req: CancelRequest):
    STOP_CTRL.trigger_stop()
    if req.id in AUTONOMOUS_JOBS:
        AUTONOMOUS_JOBS[req.id]["status"] = "cancelled"
    return {"job_id": req.id, "status": "cancelled", "cancelled_at": datetime.datetime.now().isoformat(timespec="seconds")}

def attach_to_app(fastapi_app):
    fastapi_app.include_router(router)
