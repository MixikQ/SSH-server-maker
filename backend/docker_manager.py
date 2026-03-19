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
    """Создаёт и запускает контейнер

    Args:
        ports: dict {container_port: host_port} например {80: 8080}
        command: команда для запуска в контейнере (список)
    """
    # Сначала удаляем контейнер с таким именем если он существует
    subprocess.run([DOCKER_CMD, "rm", "-f", name], capture_output=True)
    
    cmd = [DOCKER_CMD, "run", "-d", "--name", name]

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

    # Для Ubuntu с SSH - не добавляем команду, настроим после запуска
    is_ubuntu_ssh = command and "sshd" in command
    if not is_ubuntu_ssh:
        if command:
            cmd.extend(command)

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Ошибка создания контейнера: {result.stderr}")

    container_id = result.stdout.strip()

    # Для Ubuntu с SSH - настраиваем SSH внутри контейнера
    if is_ubuntu_ssh:
        setup_ssh_in_container(container_id, env_vars.get("ROOT_PASSWORD", "ubuntu"))

    return container_id


def setup_ssh_in_container(container_id, root_password):
    """Настраивает SSH сервер в контейнере
    
    Args:
        container_id: ID или имя контейнера
        root_password: пароль для root
    """
    commands = [
        ["apt-get", "update"],
        ["apt-get", "install", "-y", "openssh-server"],
        ["sh", "-c", f"echo 'root:{root_password}' | chpasswd"],
        ["sh", "-c", "echo 'PermitRootLogin yes' >> /etc/ssh/sshd_config"],
        ["sh", "-c", "echo 'PasswordAuthentication yes' >> /etc/ssh/sshd_config"],
        ["mkdir", "-p", "/run/sshd"],
    ]
    
    for cmd in commands:
        result = subprocess.run([DOCKER_CMD, "exec"] + [container_id] + cmd, capture_output=True, text=True)
        if result.returncode != 0:
            pass  # Игнорируем ошибки, некоторые команды могут не выполниться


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
    """Полностью удаляет контейнер (не просто останавливает)"""
    cmd = [DOCKER_CMD, "rm", "-f", name]
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    # Если контейнер не найден - считаем что он уже удалён
    if result.returncode != 0 and "No such container" not in result.stderr:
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


def get_docker_metrics(container_name):
    """Получает метрики Docker контейнера: uptime, CPU, RAM"""
    try:
        # Docker stats - получаем CPU и RAM
        result = subprocess.run(
            [DOCKER_CMD, "stats", "--no-stream", "--format", 
             "{{.CPUPerc}}|{{.MemUsage}}", container_name],
            capture_output=True, text=True, timeout=10
        )
        
        if result.returncode == 0 and result.stdout.strip():
            parts = result.stdout.strip().split("|")
            cpu_percent = float(parts[0].replace("%", "").strip()) if len(parts) > 0 and parts[0] else 0
            
            mem_parts = parts[1].replace("(", "").replace(")", "").split("/") if len(parts) > 1 else ["0/0"]
            ram_str = mem_parts[0].strip()
            
            # Парсим значение RAM
            ram_value = float(''.join(c for c in ram_str if c.isdigit() or c == '.'))
            ram_unit = ''.join(c for c in ram_str if c.isalpha())
            
            # Конвертируем в MB
            if "GiB" in ram_unit or "GB" in ram_unit:
                ram_mb = ram_value * 1024
            elif "MiB" in ram_unit or "MB" in ram_unit:
                ram_mb = ram_value
            elif "KiB" in ram_unit or "KB" in ram_unit:
                ram_mb = ram_value / 1024
            else:
                ram_mb = ram_value / (1024 * 1024)
            
            # Uptime - считаем с момента запуска контейнера
            result = subprocess.run(
                [DOCKER_CMD, "inspect", "-f", "{{.State.StartedAt}}", container_name],
                capture_output=True, text=True
            )
            if result.returncode == 0 and result.stdout.strip():
                from datetime import datetime, timezone
                started = result.stdout.strip().replace("Z", "+00:00")
                try:
                    start_time = datetime.fromisoformat(started)
                    now = datetime.now(timezone.utc)
                    uptime = int((now - start_time).total_seconds())
                    if uptime < 0:
                        uptime = 0
                except Exception:
                    uptime = 0
            else:
                uptime = 0
            
            return {
                "uptime": uptime,
                "cpu_percent": round(cpu_percent, 1),
                "ram_mb": round(ram_mb, 1)
            }
    except Exception:
        pass
    
    return {
        "uptime": 0,
        "cpu_percent": 0,
        "ram_mb": 0
    }
