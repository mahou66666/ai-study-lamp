from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.database import get_db
from app.models.study import AIAdviceLog
from app.services.ai_agent import AIAgentService

router = APIRouter(prefix="/api/ai", tags=["ai"])

ai_service = AIAgentService()


class ChatRequest(BaseModel):
    message: str
    sessionId: int | None = None


class ChatResponse(BaseModel):
    state: str
    lightMode: str
    brightness: int
    suggestion: str


@router.post("/chat")
async def chat(request: ChatRequest, db: Session = Depends(get_db)):
    result = await ai_service.chat(request.message)

    log = AIAdviceLog(
        user_input=request.message,
        detected_state=result.get("state", ""),
        advice=result.get("suggestion", ""),
        create_time=datetime.utcnow(),
    )
    db.add(log)
    db.commit()

    return result


@router.get("/preset")
def get_preset_messages():
    """Return preset encouraging messages for offline mode."""
    return {
        "messages": [
            "坚持就是胜利，每一步都在靠近目标。",
            "学习就像种树，最好的时间是十年前，其次是现在。",
            "累了就休息一下，但别忘了回来继续。",
            "专注的你，比任何时候都更接近梦想。",
            "今天的努力，是明天幸运的伏笔。",
            "深呼吸，放松，然后继续前进。",
            "学习是一场马拉松，保持自己的节奏。",
            "每一个不放弃的夜晚，都在为未来铺路。",
        ]
    }
