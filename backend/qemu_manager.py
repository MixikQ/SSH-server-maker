import os
import subprocess
import time
import signal
from config import VMS_DIR, QEMU_CMD, QEMU_IMG_CMD, AVAILABLE_OS

def get_base_image_path(os_name):
    """Возвращает путь к базовому образу для указанной ОС"""
    if os_name not in AVAILABLE_OS:
        raise ValueError(f"Неподдерживаемая ОС: {os_name}")
    return os.path.join(VMS_DIR, AVAILABLE_OS[os_name]["image"])

def is_process_running(pid):
    if pid is None:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False

def create_vm_image(name, os_name, size_gb):
    """Создаёт qcow2 образ на основе базового для выбранной ОС"""
    base_image = get_base_image_path(os_name)
    if not os.path.exists(base_image):
        raise RuntimeError(f"Базовый образ для {os_name} не найден: {base_image}")
    
    image_path = os.path.join(VMS_DIR, f"{name}.qcow2")
    cmd = [
        QEMU_IMG_CMD, "create", "-f", "qcow2",
        "-b", base_image,
        "-F", "qcow2",
        image_path, f"{size_gb}G"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Ошибка создания образа: {result.stderr}")
    return image_path

def launch_vm(name, image_path, cpu, ram_mb, ssh_port):
    """Запускает VM с проброшенным SSH портом (в фоне)"""
    pid_file = os.path.join(VMS_DIR, f"{name}.pid")
    
    if os.path.exists(pid_file):
        try:
            with open(pid_file) as f:
                pid = int(f.read().strip())
            if is_process_running(pid):
                return pid
            else:
                os.remove(pid_file)
        except (ProcessLookupError, ValueError, OSError):
            if os.path.exists(pid_file):
                os.remove(pid_file)

    cmd = [
        QEMU_CMD,
        "-m", str(ram_mb),
        "-smp", str(cpu),
        "-drive", f"file={image_path},format=qcow2,if=virtio",
        "-net", f"user,hostfwd=tcp::{ssh_port}-:22",
        "-daemonize",
        "-pidfile", pid_file
    ]
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Ошибка запуска QEMU: {result.stderr}")

    for _ in range(10):
        if os.path.exists(pid_file):
            with open(pid_file) as f:
                pid = int(f.read().strip())
            return pid
        time.sleep(0.5)
    
    raise RuntimeError("Не удалось получить PID запущенной VM")

def stop_vm(pid):
    if not is_process_running(pid):
        return True
    
    try:
        os.kill(pid, signal.SIGTERM)
        for _ in range(10):
            if not is_process_running(pid):
                return True
            time.sleep(0.5)
        os.kill(pid, signal.SIGKILL)
        return True
    except Exception as e:
        raise RuntimeError(f"Ошибка остановки VM: {e}")

def delete_vm_image(image_path):
    if os.path.exists(image_path):
        os.remove(image_path)