import os
import subprocess
import time
import signal
from config import VMS_DIR, QEMU_CMD, QEMU_IMG_CMD, BASE_IMAGE, DEFAULT_IMAGE_SIZE_GB

def create_vm_image(name, size_gb):
    """Создаёт qcow2 образ на основе базового (copy-on-write)"""
    image_path = os.path.join(VMS_DIR, f"{name}.qcow2")
    # Используем базовый образ как backing file
    cmd = [
        QEMU_IMG_CMD, "create", "-f", "qcow2",
        "-b", BASE_IMAGE,
        "-F", "qcow2",
        image_path, f"{size_gb}G"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Ошибка создания образа: {result.stderr}")
    return image_path

def launch_vm(name, image_path, cpu, ram_mb, ssh_port):
    """Запускает VM с проброшенным SSH портом"""
    pid_file = os.path.join(VMS_DIR, f"{name}.pid")
    if os.path.exists(pid_file):
        try:
            with open(pid_file) as f:
                pid = int(f.read().strip())
            os.kill(pid, 0)
            return pid
        except (ProcessLookupError, ValueError, OSError):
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
    """Останавливает VM по PID"""
    try:
        os.kill(pid, signal.SIGTERM)
        for _ in range(10):
            try:
                os.kill(pid, 0)
                time.sleep(0.5)
            except ProcessLookupError:
                return True
        os.kill(pid, signal.SIGKILL)
        return True
    except ProcessLookupError:
        return True
    except Exception as e:
        raise RuntimeError(f"Ошибка остановки VM: {e}")

def delete_vm_image(image_path):
    """Удаляет образ диска"""
    if os.path.exists(image_path):
        os.remove(image_path)