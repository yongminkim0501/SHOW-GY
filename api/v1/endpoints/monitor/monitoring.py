from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from middleware.websocket_manager import ws_manager

admin_router = APIRouter(prefix="/admin", tags=["admin"])

@admin_router.websocket("/ws/monitor")
async def websocket_monitor(websocket: WebSocket):
    await ws_manager.connect(websocket)

    try:
        while True:
            await websocket.receive_text()

    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception as e:
        print(f"WebSocket Error: {str(e)}")
        ws_manager.disconnect(websocket)
