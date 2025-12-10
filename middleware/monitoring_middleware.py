from starlette.middleware.base import BaseHTTPMiddleware
import time

from middleware.websocket_manager import ws_manager

connected_clients = []

class MonitoringMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        start_time = time.time()
        response = await call_next(request)
        response_time = (time.time() - start_time) * 1000

        data = {
            "url": str(request.url.path),
            "method": request.method,
            "status": response.status_code,
            "response_time": response_time
        }

        await ws_manager.broadcast(data)

        return response
