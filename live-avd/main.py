
import asyncio
import os
import secrets
import time
import logging
import json
import avd

from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse
from google import genai
from google.genai import types

logging.basicConfig(level=logging.INFO)

app = FastAPI()

# Restrict this prototype to one live connection per process.
connection_lock = asyncio.Lock()


@app.get("/")
def home():
    return FileResponse("index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.websocket("/live")
async def live(ws: WebSocket):

    await ws.accept()

    tasks = []
    lock_acquired = False

    try:
        auth = await asyncio.wait_for(
            ws.receive_json(), 15
        )

        password = os.environ.get("DEMO_PASSWORD", "")

        if not password or not secrets.compare_digest(
            str(auth.get("password", "")), password
        ):
            await ws.send_json({
                "type": "error",
                "text": "Invalid password"
            })
            return

        if os.getenv("AVD_MODE") != "live":
            await ws.send_json({
                "type": "error",
                "text": "Live AVD mode is disabled"
            })
            return

        if connection_lock.locked():
            await ws.send_json({
                "type": "error",
                "text": "Another live connection is active"
            })
            return

        await connection_lock.acquire()
        lock_acquired = True

        pending = None
        busy = False

        client = genai.Client(
            vertexai=True,
            project=os.environ["GOOGLE_CLOUD_PROJECT"],
            location=os.getenv(
                "GEMINI_LOCATION", "us-central1"
            )
        )

        config = {
            "response_modalities": ["AUDIO"],
            "input_audio_transcription": {},
            "output_audio_transcription": {},

            "system_instruction": (
                "You are DeskMate, a multilingual "
                "workplace IT assistant connected to a "
                "real Azure Virtual Desktop environment. "
                "Only the configured test user is supported. "
                "For virtual desktop issues call check_avd. "
                "For logoff requests call prepare_logoff. "
                "Explain that unsaved work may be lost. "
                "Ask the user to click Confirm on screen. "
                "Never execute logoff yourself. "
                "Only the backend confirmation workflow "
                "can execute logoff. "
                "Never claim success before backend "
                "verification. Do not invent diagnostics. "
"Only check_avd and prepare_logoff tools are available. "
"You cannot reconnect, restart, or repair an AVD session. "
"Never claim to have initiated an action without "
"a successful backend tool response confirming it. "
"If a session is Disconnected, advise the user to "
"reconnect using their Windows App or Remote Desktop client. "
"If an operation is unsupported, clearly explain that. "
"Never fabricate actions, diagnostics or results. "              
  "Only check_avd and prepare_logoff tools are available. You cannot reconnect, restart or repair AVD sessions. Never claim an action was initiated or completed without a backend response confirming that action. Clearly explain unsupported operations. Never invent diagnostics or execution results. Keep replies short."
            ),

            "tools": [{
                "function_declarations": [
                    {
                        "name": "check_avd",
                        "description": (
                            "Retrieve real AVD sessions "
                            "for the configured test user"
                        )
                    },
                    {
                        "name": "prepare_logoff",
                        "description": (
                            "Validate and prepare a real "
                            "AVD logoff. Does not execute "
                            "the operation."
                        )
                    }
                ]
            }]
        }

        async with client.aio.live.connect(
            model=os.getenv(
                "GEMINI_MODEL",
                "gemini-live-2.5-flash-native-audio"
            ),
            config=config
        ) as session:

            await ws.send_json({"type": "ready"})

            async def incoming():

                nonlocal pending, busy

                while True:

                    msg = await ws.receive()

                    if msg["type"] == "websocket.disconnect":
                        return

                    if msg.get("bytes"):

                        if not busy:
                            await session.send_realtime_input(
                                audio=types.Blob(
                                    data=msg["bytes"],
                                    mime_type="audio/pcm;rate=16000"
                                )
                            )

                    elif msg.get("text"):

                        d = json.loads(msg["text"])
                        kind = d.get("type")

                        if kind == "end":

                            await session.send_realtime_input(
                                audio_stream_end=True
                            )

                        elif kind == "text":

                            if not busy:
                                await session.send_realtime_input(
                                    text=str(
                                        d.get("text", "")
                                    )[:2000]
                                )

                        elif kind in ("confirm", "cancel"):

                            if (
                                busy
                                or not pending
                                or pending["id"] != d.get("id")
                                or time.monotonic() > pending["expiry"]
                            ):

                                await ws.send_json({
                                    "type": "result",
                                    "text": (
                                        "No valid pending action. "
                                        "Prepare again."
                                    )
                                })
                                continue

                            # Consume approval before execution.
                            action = pending
                            pending = None

                            if kind == "cancel":

                                result = (
                                    "Action cancelled. "
                                    "No changes made."
                                )

                            else:

                                busy = True

                                try:

                                    logging.info(
                                        "Approved action: %s",
                                        action["id"]
                                    )

                                    outcome = await asyncio.to_thread(
                                        avd.commit_logoff,
                                        action["target"]
                                    )

                                    result = outcome["message"]

                                    logging.info(
                                        "Action %s outcome: %s",
                                        action["id"],
                                        outcome["status"]
                                    )

                                except Exception:

                                    logging.exception(
                                        "Commit failed"
                                    )

                                    result = (
                                        "Logoff failed or could not "
                                        "be verified. Check Azure "
                                        "before retrying."
                                    )

                                finally:
                                    busy = False

                            await ws.send_json({
                                "type": "result",
                                "text": result
                            })

            async def outgoing():

                nonlocal pending, busy

                while True:

                    async for msg in session.receive():

                        if msg.tool_call:

                            responses = []

                            for call in msg.tool_call.function_calls:

                                try:

                                    if busy:

                                        result = {
                                            "error": (
                                                "Operation in progress"
                                            )
                                        }

                                    elif call.name == "check_avd":

                                        sessions = await asyncio.to_thread(
                                            avd.get_sessions
                                        )

                                        result = {
                                            "demo": False,
                                            "count": len(sessions),
                                            "sessions": [
                                                {
                                                    "name": s["name"],
                                                    "state": s["state"],
                                                    "created": s["created"]
                                                }
                                                for s in sessions
                                            ]
                                        }

                                    elif call.name == "prepare_logoff":

                                        if pending and (
                                            time.monotonic()
                                            < pending["expiry"]
                                        ):

                                            result = {
                                                "status": "pending",
                                                "message": (
                                                    "An approval is "
                                                    "already waiting"
                                                )
                                            }

                                        else:

                                            target = await asyncio.to_thread(
                                                avd.prepare_logoff
                                            )

                                            pending = {
                                                "id": secrets.token_hex(16),
                                                "expiry": (
                                                    time.monotonic() + 120
                                                ),
                                                "target": target
                                            }

                                            result = {
                                                "status": "pending",
                                                "id": pending["id"],
                                                "impact": (
                                                    "Unsaved work may be lost. "
                                                    "This is a real logoff."
                                                ),
                                                "target": target["name"]
                                            }

                                            logging.info(
                                                "Prepared action: %s",
                                                pending["id"]
                                            )

                                            await ws.send_json({
                                                "type": "approval",
                                                **result
                                            })

                                    else:

                                        result = {
                                            "error": "Action unavailable"
                                        }

                                except Exception:

                                    logging.exception(
                                        "AVD tool failed"
                                    )

                                    result = {
                                        "error": (
                                            "AVD request failed or "
                                            "session validation failed"
                                        )
                                    }

                                await ws.send_json({
                                    "type": "tool",
                                    "name": call.name,
                                    "result": result
                                })

                                responses.append(
                                    types.FunctionResponse(
                                        id=call.id,
                                        name=call.name,
                                        response=result
                                    )
                                )

                            await session.send_tool_response(
                                function_responses=responses
                            )

                        sc = msg.server_content

                        if sc:

                            if sc.interrupted:

                                await ws.send_json({
                                    "type": "interrupt"
                                })

                            for attr, kind in [
                                ("input_transcription", "user"),
                                ("output_transcription", "assistant")
                            ]:

                                tr = getattr(sc, attr, None)

                                if tr and tr.text:

                                    await ws.send_json({
                                        "type": kind,
                                        "text": tr.text
                                    })

                            if sc.model_turn:

                                for part in sc.model_turn.parts:

                                    if (
                                        part.inline_data
                                        and part.inline_data.data
                                    ):

                                        await ws.send_bytes(
                                            part.inline_data.data
                                        )

                            if sc.turn_complete:

                                await ws.send_json({
                                    "type": "turn"
                                })

            tasks = [
                asyncio.create_task(incoming()),
                asyncio.create_task(outgoing())
            ]

            done, _ = await asyncio.wait(
                tasks,
                timeout=480,
                return_when=asyncio.FIRST_COMPLETED
            )

            for task in done:
                task.result()

    except Exception:

        logging.exception("Live session failed")

        try:

            await ws.send_json({
                "type": "error",
                "text": (
                    "Live connection failed. "
                    "Check Cloud Run logs."
                )
            })

        except Exception:
            pass

    finally:

        for task in tasks:
            task.cancel()

        if tasks:
            await asyncio.gather(
                *tasks,
                return_exceptions=True
            )

        if lock_acquired:
            connection_lock.release()

        try:
            await ws.close()
        except Exception:
            pass
