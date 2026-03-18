import os
import subprocess
import time
import signal
import json
import socket
from config import VMS_DIR

DOCKER_CMD = "docker"


def is_docker_installed():
    try:
        result = subprocess.run([DOCKER_CMD, "--version"], capture_output=True, text=True)
        return result.returncode == 0
    except Exception:
        return False


def is_docker_running():
    try:
        result = subprocess.run([DOCKER_CMD, "info"], capture_output=True, text=True)
        return result.returncode == 0
    except Exception:
        return False


def get_free_port(start=8080, end=9000):
    """Находит свободный порт на хосте"""
    for port in range(start, end + 1):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(1)
        result = sock.connect_ex(('127.0.0.1', port))
        sock.close()
        if result != 0:
            return port
    raise RuntimeError(f"Нет свободных портов в диапазоне {start}-{end}")


def get_container_id(name):
    try:
        result = subprocess.run([DOCKER_CMD, "ps", "-q", "-f", f"name={name}"], capture_output=True, text=True)
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip().split("\n")[0]
    except Exception:
        pass
    return None


def is_container_running(name):
    container_id = get_container_id(name)
    if not container_id:
        return False
    try:
        result = subprocess.run([DOCKER_CMD, "inspect", "-f", "{{.State.Running}}", container_id], capture_output=True, text=True)
        return result.returncode == 0 and result.stdout.strip() == "true"
    except Exception:
        return False


def pull_image(image):
    result = subprocess.run([DOCKER_CMD, "pull", image], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Ошибка pull образа: {result.stderr}")
    return True


def create_container(name, image, ports, env_vars=None, volumes=None, command=None):
    """Создаёт контейнер
    
    Args:
        ports: dict {container_port: host_port} например {80: 8080}
        command: команда для запуска в контейнере (список)
    """
    cmd = [DOCKER_CMD, "create", "--name", name]
    
    # ports формат: {container_port: host_port}
    # Docker требует: -p host_port:container_port
    for container_port, host_port in ports.items():
        cmd.extend(["-p", f"{host_port}:{container_port}"])
    
    if volumes:
        for host_path, container_path in volumes.items():
            cmd.extend(["-v", f"{host_path}:{container_path}"])
    
    if env_vars:
        for key, value in env_vars.items():
            cmd.extend(["-e", f"{key}={value}"])
    
    cmd.append(image)
    
    # Добавляем команду если указана
    if command:
        cmd.extend(command)
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Ошибка создания контейнера: {result.stderr}")
    
    return result.stdout.strip()


def start_container(name):
    result = subprocess.run([DOCKER_CMD, "start", name], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Ошибка запуска контейнера: {result.stderr}")
    return True


def stop_container(name, timeout=10):
    result = subprocess.run([DOCKER_CMD, "stop", "-t", str(timeout), name], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Ошибка остановки контейнера: {result.stderr}")
    return True


def delete_container(name, force=False):
    if is_container_running(name):
        stop_container(name)
    
    cmd = [DOCKER_CMD, "rm"]
    if force:
        cmd.append("-f")
    cmd.append(name)
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Ошибка удаления контейнера: {result.stderr}")
    return True


def get_container_info(name):
    try:
        result = subprocess.run([DOCKER_CMD, "inspect", name], capture_output=True, text=True)
        if result.returncode == 0:
            data = json.loads(result.stdout)
            if data:
                return {
                    "id": data[0].get("Id", "")[:12],
                    "name": data[0].get("Name", "").lstrip("/"),
                    "image": data[0].get("Config", {}).get("Image", ""),
                    "status": data[0].get("State", {}).get("Status", ""),
                    "running": data[0].get("State", {}).get("Running", False),
                }
    except Exception:
        pass
    return None


def copy_files_to_container(container_name, host_path, container_path):
    result = subprocess.run([DOCKER_CMD, "cp", host_path, f"{container_name}:{container_path}"], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Ошибка копирования файлов: {result.stderr}")
    return True
