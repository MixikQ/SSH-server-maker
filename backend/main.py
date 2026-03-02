from fastapi import FastAPI, HTTPException
import uvicorn
from datetime import datetime
import os

from models import VMCreateRequest, VMResponse, VMStopRequest, VMDeleteRequest
import database
import qemu_manager
from config import VMS_DIR, BASE_IMAGE

app = FastAPI(title="VM Manager API")

os.makedirs(VMS_DIR, exist_ok=True)
database.init_db()

if not os.path.exists(BASE_IMAGE):
    print("ВНИМАНИЕ: Базовый образ Alpine не найден. Создание VM будет невозможно.")
    print(f"Ожидается файл: {BASE_IMAGE}")

@app.post("/create", response_model=VMResponse)
def create_vm(request: VMCreateRequest):
    """
    Создаёт новую виртуальную машину (QEMU).
    Параметры: name (опционально), os, cpu, ram, disk.
    """
    if not os.path.exists(BASE_IMAGE):
        raise HTTPException(status_code=500, detail="Базовый образ Alpine не найден. Загрузите образ согласно инструкции.")

    name = request.name
    if not name:
        import uuid
        name = f"vm-{uuid.uuid4().hex[:8]}"

    existing = database.get_all_instances()
    if any(inst['name'] == name for inst in existing):
        raise HTTPException(status_code=400, detail="VM с таким именем уже существует")

    try:
        port = database.get_free_port()
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))

    try:
        image_path = qemu_manager.create_vm_image(name, request.disk)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка создания образа: {e}")

    try:
        pid = qemu_manager.launch_vm(name, image_path, request.cpu, request.ram, port)
    except Exception as e:
        if os.path.exists(image_path):
            os.remove(image_path)
        raise HTTPException(status_code=500, detail=f"Ошибка запуска VM: {e}")

    instance_id = database.add_instance(
        name=name,
        type="vm",
        status="running",
        port=port,
        image_path=image_path,
        pid=pid,
        os=request.os,
        cpu=request.cpu,
        ram=request.ram,
        disk=request.disk
    )

    instance = database.get_instance(instance_id)
    return VMResponse(**instance)

@app.get("/list", response_model=list[VMResponse])
def list_vms():
    """Возвращает список всех инстансов (VM и контейнеров)"""
    instances = database.get_all_instances()
    return [VMResponse(**inst) for inst in instances]

@app.post("/stop")
def stop_vm(request: VMStopRequest):
    """Останавливает VM по ID"""
    instance = database.get_instance(request.id)
    if not instance:
        raise HTTPException(status_code=404, detail="Инстанс не найден")
    if instance['type'] != 'vm':
        raise HTTPException(status_code=400, detail="Данный эндпоинт только для VM")
    if instance['status'] != 'running':
        raise HTTPException(status_code=400, detail="VM не запущена")

    pid = instance['pid']
    try:
        qemu_manager.stop_vm(pid)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка остановки: {e}")

    database.update_instance_status(request.id, "stopped", pid=None)

    pid_file = os.path.join(VMS_DIR, f"{instance['name']}.pid")
    if os.path.exists(pid_file):
        os.remove(pid_file)

    return {"status": "stopped", "id": request.id}

@app.post("/delete")
def delete_vm(request: VMDeleteRequest):
    """Удаляет VM (останавливает, если запущена, и удаляет образ)"""
    instance = database.get_instance(request.id)
    if not instance:
        raise HTTPException(status_code=404, detail="Инстанс не найден")
    if instance['type'] != 'vm':
        raise HTTPException(status_code=400, detail="Данный эндпоинт только для VM")

    if instance['status'] == 'running':
        try:
            qemu_manager.stop_vm(instance['pid'])
        except Exception:
            pass

    try:
        qemu_manager.delete_vm_image(instance['image_path'])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка удаления образа: {e}")

    database.delete_instance(request.id)

    pid_file = os.path.join(VMS_DIR, f"{instance['name']}.pid")
    if os.path.exists(pid_file):
        os.remove(pid_file)

    return {"status": "deleted", "id": request.id}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)