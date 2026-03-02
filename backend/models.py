from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class VMCreateRequest(BaseModel):
    name: Optional[str] = None
    os: str = "alpine"
    cpu: int = 1
    ram: int = 512                       # в МБ
    disk: int = 5                         # в ГБ

class VMResponse(BaseModel):
    id: int
    name: str
    type: str = "vm"
    status: str
    created_at: datetime
    port: Optional[int] = None             # Порт для SSH
    cpu: int
    ram: int
    disk: int
    os: str

class VMStopRequest(BaseModel):
    id: int

class VMDeleteRequest(BaseModel):
    id: int