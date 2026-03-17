from fastapi import FastAPI, HTTPException
import uvicorn
from datetime import datetime
import os
import time

from models import (
    VMCreateRequest, VMResponse,
    VMStopRequest, VMStartRequest, VMRestartRequest, VMDeleteRequest
)
import database
import qemu_manager
from config import VMS_DIR, AVAILABLE_OS, check_images

app = FastAPI(title="VM Manager API with Multi-OS Support")

os.makedirs(VMS_DIR, exist_ok=True)
database.init_db()

check_images()


@app.get("/os-list")
def list_available_os():
    result = []
    for os_name, os_info in AVAILABLE_OS.items():
        image_path = os.path.join(VMS_DIR, os_info["image"])
        available = os.path.exists(image_path)
        result.append({
            "name": os_name,
            "description": os_info["description"],
            "min_disk_gb": os_info["size_gb"],
            "ssh_user": os_info["ssh_user"],
            "has_password": os_info["ssh_password"] is not None,
            "available": available,
            "image_file": os_info["image"]
        })
    return result


@app.post("/create", response_model=VMResponse)
def create_vm(request: VMCreateRequest):
    base_image_path = qemu_manager.get_base_image_path(request.os)
    if not os.path.exists(base_image_path):
        raise HTTPException(
            status_code=500,
            detail=f"Образ для ОС {request.os} не найден. Требуется файл: {base_image_path}"
        )

    name = request.name
    if not name:
        import uuid
        name = f"{request.os}-{uuid.uuid4().hex[:8]}"

    existing = database.get_all_instances()
    if any(inst['name'] == name for inst in existing):
        raise HTTPException(status_code=400, detail="VM с таким именем уже существует")

    try:
        port = database.get_free_port()
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))

    try:
        image_path = qemu_manager.create_vm_image(name, request.os, request.disk)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка создания образа: {e}")

    try:
        pid = qemu_manager.launch_vm(name, image_path, request.cpu, request.ram, port, debug_ui=False, wait_ssh=False)
    except Exception as e:
        if os.path.exists(image_path):
            qemu_manager.delete_vm(name, image_path)
        raise HTTPException(status_code=500, detail=f"Ошибка запуска VM: {e}")

    instance_id = database.add_instance(
        name=name,
        type="vm",
        status="starting",
        port=port,
        image_path=image_path,
        pid=pid,
        os=request.os,
        cpu=request.cpu,
        ram=request.ram,
        disk=request.disk
    )

    instance = database.get_instance(instance_id)

    response = VMResponse(**instance)
    if request.os in AVAILABLE_OS:
        response.ssh_user = AVAILABLE_OS[request.os]["ssh_user"]
        response.ssh_password = AVAILABLE_OS[request.os]["ssh_password"]

    return response


@app.post("/start")
def start_vm(request: VMStartRequest):
    instance = database.get_instance(request.id)
    if not instance:
        raise HTTPException(status_code=404, detail="Инстанс не найден")
    if instance['type'] != 'vm':
        raise HTTPException(status_code=400, detail="Данный эндпоинт только для VM")

    if instance['status'] == 'running':
        if instance['pid'] and qemu_manager.is_process_running(instance['pid']):
            raise HTTPException(status_code=400, detail="VM уже запущена")
        else:
            database.update_instance_status(request.id, "stopped", pid=None)

    try:
        new_port = database.get_free_port()
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))

    try:
        pid = qemu_manager.launch_vm(
            instance['name'],
            instance['image_path'],
            instance['cpu'],
            instance['ram'],
            new_port,
            wait_ssh=False
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка запуска VM: {e}")

    database.update_instance_status(request.id, "starting", pid)
    database.update_instance_port(request.id, new_port)

    return {
        "status": "started",
        "id": request.id,
        "port": new_port,
        "message": f"VM запущена, SSH порт {new_port}"
    }


@app.post("/restart")
def restart_vm(request: VMRestartRequest):
    instance = database.get_instance(request.id)
    if not instance:
        raise HTTPException(status_code=404, detail="Инстанс не найден")
    if instance['type'] != 'vm':
        raise HTTPException(status_code=400, detail="Данный эндпоинт только для VM")

    if instance['status'] == 'running' and instance['pid']:
        try:
            qemu_manager.stop_vm(instance['name'], instance['pid'])
        except Exception:
            pass

    time.sleep(1)

    try:
        new_port = database.get_free_port()
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))

    try:
        pid = qemu_manager.launch_vm(
            instance['name'],
            instance['image_path'],
            instance['cpu'],
            instance['ram'],
            new_port,
            wait_ssh=False
        )
    except Exception as e:
        database.update_instance_status(request.id, "error", pid=None)
        raise HTTPException(status_code=500, detail=f"Ошибка перезапуска VM: {e}")

    database.update_instance_status(request.id, "starting", pid)
    database.update_instance_port(request.id, new_port)

    return {
        "status": "restarted",
        "id": request.id,
        "port": new_port,
        "message": f"VM перезапущена, SSH порт {new_port}"
    }


@app.post("/stop")
def stop_vm(request: VMStopRequest):
    instance = database.get_instance(request.id)
    if not instance:
        raise HTTPException(status_code=404, detail="Инстанс не найден")
    if instance['type'] != 'vm':
        raise HTTPException(status_code=400, detail="Данный эндпоинт только для VM")

    if instance['status'] != 'running':
        raise HTTPException(status_code=400, detail="VM не запущена")

    try:
        qemu_manager.stop_vm(instance['name'], instance['pid'])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка остановки: {e}")

    database.update_instance_status(request.id, "stopped", pid=None)

    return {"status": "stopped", "id": request.id}


@app.post("/delete")
def delete_vm(request: VMDeleteRequest):
    instance = database.get_instance(request.id)
    if not instance:
        raise HTTPException(status_code=404, detail="Инстанс не найден")
    if instance['type'] != 'vm':
        raise HTTPException(status_code=400, detail="Данный эндпоинт только для VM")

    if instance['status'] == 'running' and instance['pid']:
        try:
            qemu_manager.stop_vm(instance['name'], instance['pid'])
        except Exception:
            pass

    try:
        qemu_manager.delete_vm(instance['name'], instance['image_path'])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка удаления образа: {e}")

    database.delete_instance(request.id)

    return {"status": "deleted", "id": request.id}


@app.get("/list", response_model=list[VMResponse])
def list_vms():
    instances = database.get_all_instances()
    result = []
    for inst in instances:
        if inst['type'] == 'vm' and inst['status'] == 'starting':
            inst = database.check_and_update_vm_status(inst['id'])

        vm = VMResponse(**inst)
        if inst['os'] in AVAILABLE_OS:
            vm.ssh_user = AVAILABLE_OS[inst['os']]["ssh_user"]
            vm.ssh_password = AVAILABLE_OS[inst['os']]["ssh_password"]
        result.append(vm)
    return result


@app.get("/vm/{vm_id}", response_model=VMResponse)
def get_vm(vm_id: int):
    instance = database.get_instance(vm_id)
    if not instance:
        raise HTTPException(status_code=404, detail="VM не найдена")

    if instance['type'] == 'vm' and instance['status'] == 'starting':
        instance = database.check_and_update_vm_status(vm_id)

    vm = VMResponse(**instance)
    if instance['os'] in AVAILABLE_OS:
        vm.ssh_user = AVAILABLE_OS[instance['os']]["ssh_user"]
        vm.ssh_password = AVAILABLE_OS[instance['os']]["ssh_password"]

    return vm


@app.get("/vm/{vm_id}/status")
def get_vm_status(vm_id: int):
    instance = database.get_instance(vm_id)
    if not instance:
        raise HTTPException(status_code=404, detail="VM не найдена")

    if instance['type'] == 'vm' and instance['status'] == 'starting':
        instance = database.check_and_update_vm_status(vm_id)

    return {
        "id": instance['id'],
        "name": instance['name'],
        "status": instance['status'],
        "port": instance.get('port')
    }


@app.get("/vm/{vm_id}/guest-agent")
def get_guest_agent_status(vm_id: int):
    instance = database.get_instance(vm_id)
    if not instance:
        raise HTTPException(status_code=404, detail="VM не найдена")

    ga_status = qemu_manager.get_vm_status_via_guest_agent(instance['name'])

    if ga_status:
        return {
            "id": instance['id'],
            "name": instance['name'],
            "guest_agent": ga_status
        }

    raise HTTPException(status_code=404, detail="Guest Agent не доступен")


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
