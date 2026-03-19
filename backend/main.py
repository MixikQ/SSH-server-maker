from fastapi import FastAPI, HTTPException, UploadFile, File
import uvicorn
from datetime import datetime
import os
import time
import shutil
import socket
import threading

from models import (
    VMCreateRequest, VMResponse,
    VMStopRequest, VMStartRequest, VMRestartRequest, VMDeleteRequest,
    DockerCreateRequest, DockerResponse,
    DockerStopRequest, DockerStartRequest, DockerRestartRequest, DockerDeleteRequest
)
import database
import qemu_manager
import docker_manager
from config import VMS_DIR, AVAILABLE_OS, check_images

CONTAINERS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "containers")
os.makedirs(CONTAINERS_DIR, exist_ok=True)

app = FastAPI(title="VM and Docker Manager API")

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


@app.get("/docker-images")
def list_docker_images():
    return [
        {"name": "nginx:latest", "description": "Nginx web server", "default_port": 80},
        {"name": "ubuntu:latest", "description": "Ubuntu Linux (с SSH)", "default_port": 22},
    ]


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
        pid = qemu_manager.launch_vm(name, image_path, request.cpu, request.ram, port, debug_ui=False)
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
        disk=request.disk,
        lifetime=request.lifetime
    )

    instance = database.get_instance(instance_id)

    response = VMResponse(**instance)
    if request.os in AVAILABLE_OS:
        response.ssh_user = AVAILABLE_OS[request.os]["ssh_user"]
        response.ssh_password = AVAILABLE_OS[request.os]["ssh_password"]

    return response


@app.post("/docker/create", response_model=DockerResponse)
def create_docker(request: DockerCreateRequest):
    if not docker_manager.is_docker_installed():
        raise HTTPException(status_code=503, detail="Docker не установлен")

    if not docker_manager.is_docker_running():
        raise HTTPException(status_code=503, detail="Docker не запущен")

    name = request.name
    if not name:
        import uuid
        name = f"container-{uuid.uuid4().hex[:8]}"
    else:
        import uuid
        name = f"{name}-{uuid.uuid4().hex[:4]}"

    docker_manager.delete_container(name, force=True)

    existing = database.get_all_instances()
    if any(inst['name'] == name for inst in existing):
        raise HTTPException(status_code=400, detail="Контейнер с таким именем уже существует")

    try:
        docker_manager.pull_image(request.image)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    env_vars = request.env_vars or {}
    is_ubuntu = "ubuntu" in request.image
    
    if is_ubuntu:
        import subprocess
        result = subprocess.run(["docker", "images", "-q", "ubuntu-ssh:latest"], capture_output=True, text=True)
        if not result.stdout.strip():
            dockerfile_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dockerfiles", "ubuntu-ssh.Dockerfile")
            subprocess.run(["docker", "build", "-f", dockerfile_path, "-t", "ubuntu-ssh:latest", os.path.dirname(dockerfile_path)], capture_output=True)
        image_to_use = "ubuntu-ssh:latest"

        host_port = docker_manager.get_free_port(start=2222, end=9000)
        ports = {"22": host_port}
    else:
        image_to_use = request.image

        ports = request.ports or {}
        if not ports:
            container_port = 80

            host_port = docker_manager.get_free_port(start=81, end=9000)
            ports = {str(container_port): host_port}
        else:
            new_ports = {}
            for container_port, host_port in ports.items():
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(1)
                result = sock.connect_ex(('127.0.0.1', int(host_port)))
                sock.close()

                if result == 0:
                    free_port = docker_manager.get_free_port(start=81, end=9000)
                    new_ports[container_port] = free_port
                else:
                    new_ports[container_port] = host_port
            ports = new_ports

    try:
        docker_manager.create_container(name, image_to_use, ports, request.env_vars, request.volumes)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    container_id = docker_manager.get_container_id(name)

    instance_id = database.add_instance(
        name=name,
        type="docker",
        status="running",
        container_id=container_id,
        docker_image=request.image,
        docker_ports=ports,
        docker_env=request.env_vars,
        lifetime=request.lifetime
    )

    instance = database.get_instance(instance_id)
    return DockerResponse(**instance)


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
            new_port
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


@app.post("/docker/start")
def start_docker(request: DockerStartRequest):
    instance = database.get_instance(request.id)
    if not instance:
        raise HTTPException(status_code=404, detail="Инстанс не найден")
    if instance['type'] != 'docker':
        raise HTTPException(status_code=400, detail="Данный эндпоинт только для Docker")

    if instance['status'] == 'running':
        raise HTTPException(status_code=400, detail="Контейнер уже запущен")

    try:
        docker_manager.start_container(instance['name'])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    container_id = docker_manager.get_container_id(instance['name'])
    database.update_instance_status(request.id, "running")
    database.update_instance_container_id(request.id, container_id)

    return {
        "status": "started",
        "id": request.id,
        "message": "Контейнер запущен"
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
            new_port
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


@app.post("/docker/restart")
def restart_docker(request: DockerRestartRequest):
    instance = database.get_instance(request.id)
    if not instance:
        raise HTTPException(status_code=404, detail="Инстанс не найден")
    if instance['type'] != 'docker':
        raise HTTPException(status_code=400, detail="Данный эндпоинт только для Docker")

    try:
        docker_manager.stop_container(instance['name'], timeout=5)
        time.sleep(1)
        docker_manager.start_container(instance['name'])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    container_id = docker_manager.get_container_id(instance['name'])
    database.update_instance_status(request.id, "running")
    database.update_instance_container_id(request.id, container_id)

    return {
        "status": "restarted",
        "id": request.id,
        "message": "Контейнер перезапущен"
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


@app.post("/docker/stop")
def stop_docker(request: DockerStopRequest):
    instance = database.get_instance(request.id)
    if not instance:
        raise HTTPException(status_code=404, detail="Инстанс не найден")
    if instance['type'] != 'docker':
        raise HTTPException(status_code=400, detail="Данный эндпоинт только для Docker")

    if instance['status'] != 'running':
        raise HTTPException(status_code=400, detail="Контейнер не запущен")

    try:
        docker_manager.stop_container(instance['name'])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    database.update_instance_status(request.id, "stopped")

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


@app.post("/docker/delete")
def delete_docker(request: DockerDeleteRequest):
    instance = database.get_instance(request.id)
    if not instance:
        raise HTTPException(status_code=404, detail="Инстанс не найден")
    if instance['type'] != 'docker':
        raise HTTPException(status_code=400, detail="Данный эндпоинт только для Docker")

    container_files_dir = os.path.join(CONTAINERS_DIR, instance['name'])
    if os.path.exists(container_files_dir):
        try:
            import shutil
            shutil.rmtree(container_files_dir)
        except Exception:
            pass

    try:
        docker_manager.delete_container(instance['name'], force=True)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    database.delete_instance(request.id)

    return {"status": "deleted", "id": request.id}


@app.get("/list", response_model=list[VMResponse])
def list_vms():
    """Возвращает список только VM (не контейнеры)"""
    expired = database.check_expired_instances()
    for exp in expired:
        if exp['type'] == 'vm':
            qemu_manager.stop_vm(exp['name'], exp['pid'])
            if exp['image_path']:
                qemu_manager.delete_vm(exp['name'], exp['image_path'])
        elif exp['type'] == 'docker':
            docker_manager.delete_container(exp['name'], force=True)
        database.delete_expired_instance(exp['id'])
    
    instances = database.get_all_instances()
    result = []
    for inst in instances:
        if inst['type'] != 'vm':
            continue

        if inst['status'] == 'starting':
            inst = database.check_and_update_vm_status(inst['id'])

        vm = VMResponse(**inst)
        if inst['os'] in AVAILABLE_OS:
            vm.ssh_user = AVAILABLE_OS[inst['os']]["ssh_user"]
            vm.ssh_password = AVAILABLE_OS[inst['os']]["ssh_password"]
        result.append(vm)
    return result


@app.get("/docker/list", response_model=list[DockerResponse])
def list_docker():
    expired = database.check_expired_instances()
    for exp in expired:
        if exp['type'] == 'vm':
            qemu_manager.stop_vm(exp['name'], exp['pid'])
            if exp['image_path']:
                qemu_manager.delete_vm(exp['name'], exp['image_path'])
        elif exp['type'] == 'docker':
            container_files_dir = os.path.join(CONTAINERS_DIR, exp['name'])
            if os.path.exists(container_files_dir):
                try:
                    import shutil
                    shutil.rmtree(container_files_dir)
                except Exception:
                    pass
            
            docker_manager.delete_container(exp['name'], force=True)
        database.delete_expired_instance(exp['id'])
    
    instances = database.get_all_instances()
    result = []
    for inst in instances:
        if inst['type'] == 'docker':
            container_info = docker_manager.get_container_info(inst['name'])
            if container_info:
                inst['status'] = 'running' if container_info['running'] else 'stopped'
                database.update_instance_status(inst['id'], inst['status'])

            result.append(DockerResponse(**inst))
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


@app.get("/vm/{vm_id}/metrics")
def get_vm_metrics(vm_id: int):
    """Получает метрики VM: uptime, CPU, RAM"""
    instance = database.get_instance(vm_id)
    if not instance:
        raise HTTPException(status_code=404, detail="VM не найдена")
    if instance['type'] != 'vm':
        raise HTTPException(status_code=400, detail="Не VM")

    metrics = qemu_manager.get_vm_metrics(instance['name'], instance.get('pid'))
    
    return {
        "id": instance['id'],
        "name": instance['name'],
        "status": instance['status'],
        "metrics": metrics or {}
    }


@app.get("/docker/{container_id}/metrics")
def get_docker_metrics(container_id: int):
    """Получает метрики Docker контейнера: uptime, CPU, RAM"""
    instance = database.get_instance(container_id)
    if not instance:
        raise HTTPException(status_code=404, detail="Контейнер не найден")
    if instance['type'] != 'docker':
        raise HTTPException(status_code=400, detail="Не Docker контейнер")

    metrics = docker_manager.get_docker_metrics(instance['name'])
    
    return {
        "id": instance['id'],
        "name": instance['name'],
        "status": instance['status'],
        "metrics": metrics or {}
    }


@app.post("/docker/{container_id}/upload")
def upload_files(container_id: int, files: list[UploadFile] = File(...)):
    """Загрузка файлов в арендованный контейнер"""
    instance = database.get_instance(container_id)
    if not instance:
        raise HTTPException(status_code=404, detail="Контейнер не найден")
    if instance['type'] != 'docker':
        raise HTTPException(status_code=400, detail="Не Docker контейнер")

    container_name = instance['name']
    upload_dir = os.path.join(CONTAINERS_DIR, container_name)
    os.makedirs(upload_dir, exist_ok=True)

    uploaded_files = []
    for file in files:
        file_path = os.path.join(upload_dir, file.filename)
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        uploaded_files.append(file.filename)
        
        docker_manager.copy_files_to_container(
            container_name,
            file_path,
            f"/usr/share/nginx/html/{file.filename}"
        )

    return {
        "status": "uploaded",
        "container": container_name,
        "files": uploaded_files,
        "path": upload_dir
    }


@app.get("/docker/{container_id}/files")
def list_files(container_id: int):
    """Список загруженных файлов в контейнере"""
    instance = database.get_instance(container_id)
    if not instance:
        raise HTTPException(status_code=404, detail="Контейнер не найден")
    if instance['type'] != 'docker':
        raise HTTPException(status_code=400, detail="Не Docker контейнер")

    container_name = instance['name']
    upload_dir = os.path.join(CONTAINERS_DIR, container_name)
    
    if not os.path.exists(upload_dir):
        return {"files": []}
    
    files = os.listdir(upload_dir)
    return {
        "container": container_name,
        "path": upload_dir,
        "files": files
    }


def cleanup_expired_loop():
    while True:
        try:
            time.sleep(30)
            
            expired = database.check_expired_instances()
            for exp in expired:
                if exp['type'] == 'vm':
                    qemu_manager.stop_vm(exp['name'], exp['pid'])
                    if exp['image_path']:
                        qemu_manager.delete_vm(exp['name'], exp['image_path'])
                elif exp['type'] == 'docker':
                    container_files_dir = os.path.join(CONTAINERS_DIR, exp['name'])
                    if os.path.exists(container_files_dir):
                        try:
                            shutil.rmtree(container_files_dir)
                        except Exception:
                            pass
                    docker_manager.delete_container(exp['name'], force=True)
                database.delete_expired_instance(exp['id'])
        except Exception:
            pass


if __name__ == "__main__":
    cleanup_thread = threading.Thread(target=cleanup_expired_loop, daemon=True)
    cleanup_thread.start()
    
    uvicorn.run(app, host="0.0.0.0", port=8000)
