"""Small public-demo request guard; not a general production auth layer."""
import time
from collections import deque
from starlette.responses import JSONResponse


class DemoGuard:
    def __init__(self, app, per_minute=90, max_bytes=1_000_000):
        self.app=app; self.per_minute=per_minute; self.max_bytes=max_bytes; self.recent=deque()

    async def __call__(self, scope, receive, send):
        if scope['type']!='http' or scope['path'] not in ('/predict','/static','/health/demo','/api/repository/scan','/api/repository/snapshots','/api/repository/history'):
            return await self.app(scope,receive,send)
        now=time.monotonic()
        while self.recent and self.recent[0]<now-60: self.recent.popleft()
        if len(self.recent)>=self.per_minute:
            return await JSONResponse({'detail':'Demo request limit reached; try again in a minute.'},429)(scope,receive,send)
        self.recent.append(now)
        if scope['method']=='POST':
            chunks=[]; size=0
            while True:
                message=await receive()
                if message['type']=='http.disconnect': return
                data=message.get('body',b''); size+=len(data)
                if size>self.max_bytes:
                    return await JSONResponse({'detail':'Request body too large.'},413)(scope,receive,send)
                chunks.append(data)
                if not message.get('more_body',False): break
            body=b''.join(chunks); delivered=False
            async def replay():
                nonlocal delivered
                if not delivered:
                    delivered=True; return {'type':'http.request','body':body,'more_body':False}
                return await receive()
            return await self.app(scope,replay,send)
        return await self.app(scope,receive,send)
