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
    lifetime: Optional[int] = Field(default=None, ge=30, le=600, description="Время жизни в секундах (30-600)")


class DockerCreateRequest(BaseModel):
    name: Optional[str] = None
    image: str = Field(default="nginx:latest")
    ports: Dict[str, int] = Field(default={"80": 8080})
    env_vars: Optional[Dict[str, str]] = None
    volumes: Optional[Dict[str, str]] = None
    lifetime: Optional[int] = Field(default=None, ge=30, le=600, description="Время жизни в секундах (30-600)")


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
