# api_server.py
# Phase 7f-a/b: FastAPI backend + WebSocket bridge for web UI.
from __future__ import annotations

import asyncio
import json
import uuid
from typing import Dict, Any, List

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from rich.console import Console

from meta_orchestrator.memory.chat_session import (
    create_session,
    add_turn,
    get_turns,
)
from meta_orchestrator.memory.db import get_connection

from main import _run_single_task, startup_check  # reuse your pipeline

console = Console()

app = FastAPI(title="FREE-MULTIAGENT-AI Web API", version="0.1.0")

# ── CORS for Vite dev server ────────────────────────────────
origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins      = origins,
    allow_credentials  = True,
    allow_methods      = ["*"],
    allow_headers      = ["*"],
)


# ── In-memory run registry (very simple) ─────────────────────
_ACTIVE_RUNS: Dict[str, Dict[str, Any]] = {}


# ─────────────────────────────────────────────────────────────
# REST ENDPOINTS
# ─────────────────────────────────────────────────────────────

@app.post("/api/run")
async def api_run(payload: Dict[str, Any]) -> JSONResponse:
    """
    Start a new build from the web UI.

    Body:
      {
        "request": "Build a Flutter todo app...",
        "mode": "new" | "fix" | "feature" | "debug",
        "quality": "standard" | "high"
      }

    Returns:
      { "run_id": "...", "session_id": "...", "status": "started" }
    """
    if not startup_check():
        return JSONResponse(
            {"error": "Startup check failed. See server logs."},
            status_code=500,
        )

    request_text = (payload.get("request") or "").strip()
    mode         = payload.get("mode") or "new"
    quality      = payload.get("quality") or "standard"

    if not request_text:
        return JSONResponse({"error": "request is required"}, status_code=400)

    # Generate a synthetic run_id for this web session
    run_id = str(uuid.uuid4())

    # Create chat session
    session_id = create_session(run_id=run_id, project_name="", mode="web")
    add_turn(
        session_id = session_id,
        run_id     = run_id,
        role       = "user",
        content    = request_text,
        turn_type  = "message",
        metadata   = {"source": "web_ui"},
    )

    # Register as active run
    _ACTIVE_RUNS[run_id] = {
        "status":       "started",
        "session_id":   session_id,
        "mode":         mode,
        "quality":      quality,
        "request":      request_text,
        "result":       None,
    }

    # Kick off pipeline in background thread so HTTP returns fast
    loop = asyncio.get_running_loop()
    loop.run_in_executor(
        None,
        _run_pipeline_sync,
        run_id,
        session_id,
        request_text,
        mode,
        quality,
    )

    return JSONResponse(
        {"run_id": run_id, "session_id": session_id, "status": "started"},
        status_code=200,
    )


def _run_pipeline_sync(
    run_id:      str,
    session_id:  str,
    request:     str,
    mode:        str,
    quality:     str,
) -> None:
    """
    Blocking helper: runs the existing _run_single_task pipeline
    in the same way main.py does, but logs to chat_session.
    """
    try:
        console.print(f"\n[cyan]🌐 Web run started:[/cyan] run_id={run_id}")
        # We don't have index/total context here; set to 1/1
        _run_single_task(
            request     = request,
            mode        = mode,
            index       = 1,
            total       = 1,
            extra_state = {
                "interactive_mode": False,        # web is non-interactive for now
                "quality_mode":     quality,
                "run_id":           run_id,
            },
        )
        _ACTIVE_RUNS[run_id]["status"] = "completed"
    except Exception as e:
        console.print(f"[red]Web run failed:[/red] {e}")
        _ACTIVE_RUNS[run_id]["status"] = "failed"


@app.get("/api/status/{run_id}")
async def api_status(run_id: str) -> JSONResponse:
    """
    Get high-level status for a run.
    """
    info = _ACTIVE_RUNS.get(run_id)
    if not info:
        return JSONResponse({"error": "run not found"}, status_code=404)
    return JSONResponse(
        {"run_id": run_id, "status": info.get("status", "unknown")},
        status_code=200,
    )


@app.get("/api/session/{session_id}/turns")
async def api_get_turns(session_id: str, limit: int = 100) -> JSONResponse:
    """
    Return recent chat turns for a given session_id.
    """
    turns = get_turns(session_id, limit=limit)
    # Simple projection for the UI
    items = [
        {
            "id":        t["id"],
            "role":      t["role"],
            "content":   t["content"],
            "turn_type": t["turn_type"],
            "created_at": t["created_at"],
        }
        for t in turns
    ]
    return JSONResponse({"session_id": session_id, "turns": items}, status_code=200)


@app.get("/api/tasks")
async def api_tasks(limit: int = 50) -> JSONResponse:
    """
    Simple tasks listing for dashboard (optional, Phase 7f-d).
    """
    try:
        conn = get_connection()
        cur  = conn.cursor()
        cur.execute(
            """
            SELECT id, project_id, title, status, department, role_required,
                   priority, retry_count, max_retries, created_at, updated_at
            FROM tasks
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        )
        rows = [dict(r) for r in cur.fetchall()]
        return JSONResponse({"tasks": rows}, status_code=200)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


# ─────────────────────────────────────────────────────────────
# WEBSOCKET ENDPOINT
# ─────────────────────────────────────────────────────────────

@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    """
    WebSocket bridge for streaming chat/turn updates.

    Client connects with:
      ws://localhost:8000/ws/chat?session_id=...&run_id=...

    Server:
      - Accepts connection
      - Periodically polls new turns and sends them as JSON
      - (Future) Can receive client messages for clarifications/HITL
    """
    await websocket.accept()

    params     = websocket.query_params
    session_id = params.get("session_id") or ""
    run_id     = params.get("run_id") or ""

    if not session_id or not run_id:
        await websocket.send_json({"type": "error", "message": "session_id and run_id are required"})
        await websocket.close()
        return

    console.print(
        f"[cyan]🔌 WebSocket connected[/cyan] "
        f"session_id={session_id} run_id={run_id}"
    )

    # Track last turn id to avoid resending
    last_seen_ids: set[str] = set()

    try:
        while True:
            # 1. Check if client sent anything (future HITL)
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=0.1)
                # For now, treat any inbound message as a user turn
                add_turn(
                    session_id = session_id,
                    run_id     = run_id,
                    role       = "user",
                    content    = msg,
                    turn_type  = "message",
                    metadata   = {"source": "web_ws"},
                )
            except asyncio.TimeoutError:
                pass
            except WebSocketDisconnect:
                break

            # 2. Send any new turns
            turns = get_turns(session_id, limit=200)
            for t in turns:
                if t["id"] in last_seen_ids:
                    continue
                await websocket.send_json(
                    {
                        "type":      "turn",
                        "id":        t["id"],
                        "role":      t["role"],
                        "content":   t["content"],
                        "turn_type": t["turn_type"],
                        "created_at": t["created_at"],
                    }
                )
                last_seen_ids.add(t["id"])

            # 3. Check run status and send heartbeat
            status = _ACTIVE_RUNS.get(run_id, {}).get("status", "unknown")
            await websocket.send_json({"type": "status", "status": status})

            if status in ("completed", "failed"):
                break

            await asyncio.sleep(0.8)

    except WebSocketDisconnect:
        console.print(
            f"[yellow]🔌 WebSocket disconnected[/yellow] "
            f"session_id={session_id} run_id={run_id}"
        )
    except Exception as e:
        console.print(f"[red]WebSocket error:[/red] {e}")
    finally:
        await websocket.close()
