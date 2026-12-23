"""Small single-process request limits suitable for the SQLite demo."""
import hashlib
import json
import time


class RequestLimits:
    def __init__(self,app,max_body=65536):
        self.app,self.max_body=app,max_body
        self.windows={}

    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":
            return await self.app(scope,receive,send)
        async def reject(status,message):
            data=json.dumps({"error":"rate_limited" if status==429 else "invalid_request","message":message}).encode()
            await send({"type":"http.response.start","status":status,"headers":[(b"content-type",b"application/json"),(b"retry-after",b"60")]})
            await send({"type":"http.response.body","body":data})
        path=scope.get("path","")
        headers=dict(scope.get("headers",[]))
        ip=str(scope.get("client",("unknown",))[0])
        identity=hashlib.sha256(headers.get(b"authorization",b"")).hexdigest() if b"authorization" in headers else ip
        if path.startswith("/api/") or path.startswith("/mcp"):
            now=time.monotonic()
            bucket="auth" if path in ("/api/auth/login","/api/auth/signup") else "eval" if path=="/api/eval/token" else "api"
            if bucket in ("auth","eval"):
                identity=ip
            cap={"auth":20,"eval":60,"api":600}[bucket]
            key=(identity,bucket)
            start,count=self.windows.get(key,(now,0))
            if now-start>=60:
                start,count=now,0
            if count>=cap:
                return await reject(429,"Too many requests. Wait a minute before retrying.")
            if key not in self.windows and len(self.windows)>=10000:
                self.windows={k:v for k,v in self.windows.items() if now-v[0]<60}
                if len(self.windows)>=10000:
                    return await reject(429,"Request capacity reached. Try again in a minute.")
            self.windows[key]=(start,count+1)
        if scope.get("method") in ("POST","PUT","PATCH"):
            chunks=[]
            size=0
            while True:
                event=await receive()
                if event["type"]=="http.disconnect":
                    return
                chunk=event.get("body",b"")
                size+=len(chunk)
                if size>self.max_body:
                    return await reject(413,"Request body is too large")
                chunks.append(chunk)
                if not event.get("more_body"):
                    break
            pending=True
            async def replay():
                nonlocal pending
                if pending:
                    pending=False
                    return {"type":"http.request","body":b"".join(chunks),"more_body":False}
                return await receive()
            return await self.app(scope,replay,send)
        return await self.app(scope,receive,send)
