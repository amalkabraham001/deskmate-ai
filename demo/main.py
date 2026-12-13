import asyncio, os, secrets, time, logging
from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse
from google import genai
from google.genai import types
app=FastAPI()
@app.get('/')
def home(): return FileResponse('index.html')
@app.get('/health')
def health(): return {'status':'ok'}
@app.websocket('/live')
async def live(ws:WebSocket):
    await ws.accept()
    tasks=[]
    try:
        auth=await asyncio.wait_for(ws.receive_json(),15)
        password=os.environ.get('DEMO_PASSWORD','')
        if not password or not secrets.compare_digest(str(auth.get('password','')),password):
            await ws.send_json({'type':'error','text':'Invalid demo password'}); return
        state='Active'; pending=None
        client=genai.Client(vertexai=True,project=os.environ['GOOGLE_CLOUD_PROJECT'],location=os.getenv('GEMINI_LOCATION','us-central1'))
        config={'response_modalities':['AUDIO'],'input_audio_transcription':{},'output_audio_transcription':{},'system_instruction':'You are DeskMate, a multilingual workplace IT assistant. All AVD data and actions are simulated. For virtual desktop issues call check_avd. For logoff requests call prepare_logoff, explain unsaved work risk and ask the user to click Confirm on screen. Never claim execution before backend confirmation. For other issues offer safe guidance. Only check_avd and prepare_logoff tools are available. You cannot reconnect, restart or repair AVD sessions. Never claim an action was initiated or completed without a backend response confirming that action. Clearly explain unsupported operations. Never invent diagnostics or execution results. Keep replies short.','tools':[{'function_declarations':[{'name':'check_avd','description':'Check the demo employee AVD session'},{'name':'prepare_logoff','description':'Prepare simulated logoff of the demo employee session; does not execute'}]}]}
        async with client.aio.live.connect(model=os.getenv('GEMINI_MODEL','gemini-live-2.5-flash-native-audio'),config=config) as session:
            await ws.send_json({'type':'ready'})
            async def incoming():
                nonlocal state,pending
                while True:
                    msg=await ws.receive()
                    if msg['type']=='websocket.disconnect': return
                    if msg.get('bytes'):
                        await session.send_realtime_input(audio=types.Blob(data=msg['bytes'],mime_type='audio/pcm;rate=16000'))
                    elif msg.get('text'):
                        import json
                        d=json.loads(msg['text']); kind=d.get('type')
                        if kind=='end': await session.send_realtime_input(audio_stream_end=True)
                        elif kind=='text': await session.send_realtime_input(text=str(d.get('text',''))[:2000])
                        elif kind in ('confirm','cancel'):
                            if not pending or pending['id']!=d.get('id') or time.monotonic()>pending['expiry'] or state!='Active':
                                await ws.send_json({'type':'result','text':'No valid pending action. Prepare again.'}); continue
                            pending=None
                            if kind=='confirm': state='LoggedOff'; result='Simulated logoff completed and verified: session is LoggedOff.'
                            else: result='Action cancelled. No changes made.'
                            await ws.send_json({'type':'result','text':result})
            async def outgoing():
                nonlocal pending
                while True:
                    async for msg in session.receive():
                        if msg.tool_call:
                            responses=[]
                            for call in msg.tool_call.function_calls:
                                if call.name=='check_avd':
                                    result={'demo':True,'session':'AVD-1001','host':'avd-demo-01','state':state,'finding':'Simulated high CPU' if state=='Active' else 'No active session'}
                                elif call.name=='prepare_logoff' and state=='Active':
                                    pending={'id':secrets.token_hex(6),'expiry':time.monotonic()+120}; result={'status':'pending','id':pending['id'],'impact':'Unsaved work may be lost','target':'AVD-1001'}
                                    await ws.send_json({'type':'approval',**result})
                                else: result={'error':'Action unavailable'}
                                await ws.send_json({'type':'tool','name':call.name,'result':result})
                                responses.append(types.FunctionResponse(id=call.id,name=call.name,response=result))
                            await session.send_tool_response(function_responses=responses)
                        sc=msg.server_content
                        if sc:
                            if sc.interrupted: await ws.send_json({'type':'interrupt'})
                            for attr,kind in [('input_transcription','user'),('output_transcription','assistant')]:
                                tr=getattr(sc,attr,None)
                                if tr and tr.text: await ws.send_json({'type':kind,'text':tr.text})
                            if sc.model_turn:
                                for part in sc.model_turn.parts:
                                    if part.inline_data and part.inline_data.data: await ws.send_bytes(part.inline_data.data)
                            if sc.turn_complete: await ws.send_json({'type':'turn'})
            tasks=[asyncio.create_task(incoming()),asyncio.create_task(outgoing())]
            done,_=await asyncio.wait(tasks,timeout=480,return_when=asyncio.FIRST_COMPLETED)
            for t in done: t.result()
    except Exception:
        logging.exception('Live session failed')
        try: await ws.send_json({'type':'error','text':'Live connection failed. Check Cloud Run logs, model region and IAM.'})
        except Exception: pass
    finally:
        for t in tasks: t.cancel()
        if tasks: await asyncio.gather(*tasks,return_exceptions=True)
        try: await ws.close()
        except Exception: pass
