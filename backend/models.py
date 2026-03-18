from pydantic import BaseModel, Field, validator
from typing import Optional, Literal, Dict
from datetime import datetime

OSType = Literal["alpine", "ubuntu", "debian", "cirros"]


class VMCreateRequest(BaseModel):
    name: Optional[str] = None
    os: OSType = Field(default="alpine")
    cpu: int = Field(default=1, ge=1, le=8)
    ram: int = Field(default=512, ge=256, le=16384)
    disk: Optional[int] = Field(default=None)

    @validator('disk', always=True)
    def validate_disk(cls, v, values):
        if 'os' in values:
            from config import AVAILABLE_OS
            min_disk = AVAILABLE_OS[values['os']]["size_gb"]
            if v is None:
                return min_disk
            if v < min_disk:
                raise ValueError(f"Для ОС {values['os']} минимальный размер диска {min_disk} ГБ")
        return v


class DockerCreateRequest(BaseModel):
    name: Optional[str] = None
    image: str = Field(default="nginx:latest")
    ports: Dict[str, int] = Field(default={"80": 8080})
    env_vars: Optional[Dict[str, str]] = None
    volumes: Optional[Dict[str, str]] = None


class VMResponse(BaseModel):
    id: int
    name: str
    type: str = "vm"
    status: str
    created_at: datetime
    port: Optional[int] = None
    cpu: int
    ram: int
    disk: int
    os: str
    ssh_user: Optional[str] = None
    ssh_password: Optional[str] = None


class DockerResponse(BaseModel):
    id: int
    name: str
    type: str = "docker"
    status: str
    created_at: datetime
    image: str
    ports: Dict[str, int]
    container_id: Optional[str] = None
    
    class Config:
        from_attributes = True


class VMStopRequest(BaseModel):
    id: int


class VMStartRequest(BaseModel):
    id: int


class VMRestartRequest(BaseModel):
    id: int


class VMDeleteRequest(BaseModel):
    id: int


class DockerStopRequest(BaseModel):
    id: int


class DockerStartRequest(BaseModel):
    id: int


class DockerRestartRequest(BaseModel):
    id: int


class DockerDeleteRequest(BaseModel):
    id: int
