import os
import subprocess
import time
import signal
from config import VMS_DIR, QEMU_CMD, QEMU_IMG_CMD, AVAILABLE_OS


def get_base_image_path(os_name):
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


def get_pid_file_path(name):
    return os.path.join(VMS_DIR, f"{name}.pid")


def cleanup_pid_file(name):
    pid_file = get_pid_file_path(name)
    if os.path.exists(pid_file):
        try:
            os.remove(pid_file)
        except OSError:
            pass


def create_vm_image(name, os_name, size_gb):
    base_image = get_base_image_path(os_name)
    if not os.path.exists(base_image):
        raise RuntimeError(f"Базовый образ для {os_name} не найден: {base_image}")

    image_path = os.path.join(VMS_DIR, f"{name}.qcow2")

    try:
        import shutil
        shutil.copy2(base_image, image_path)
    except Exception as e:
        raise RuntimeError(f"Ошибка копирования образа: {e}")

    get_size_cmd = [QEMU_IMG_CMD, "info", "--output=json", image_path]
    result = subprocess.run(get_size_cmd, capture_output=True, text=True)
    if result.returncode != 0:
        os.remove(image_path)
        raise RuntimeError(f"Ошибка получения информации об образе: {result.stderr}")

    import json
    info = json.loads(result.stdout)
    current_size_gb = int(info.get("virtual-size", 0) / (1024**3))

    if size_gb > current_size_gb:
        resize_cmd = [
            QEMU_IMG_CMD, "resize",
            image_path,
            f"{size_gb}G"
        ]
        result = subprocess.run(resize_cmd, capture_output=True, text=True)
        if result.returncode != 0:
            os.remove(image_path)
            raise RuntimeError(f"Ошибка изменения размера образа: {result.stderr}")

    return image_path


def launch_vm(name, image_path, cpu, ram_mb, ssh_port, debug_ui=False):
    pid_file = get_pid_file_path(name)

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

    if not os.path.exists(image_path):
        raise RuntimeError(f"Образ VM не найден: {image_path}")

    abs_image_path = os.path.abspath(image_path)

    if debug_ui:
        cmd = [
            QEMU_CMD,
            "-m", str(ram_mb),
            "-smp", str(cpu),
            "-display", "curses",
            "-drive", f"file={abs_image_path},format=qcow2,if=virtio",
            "-netdev", f"user,id=net0,hostfwd=tcp::{ssh_port}-:22",
            "-device", "virtio-net-pci,netdev=net0",
            "-pidfile", pid_file
        ]
        result = subprocess.run(
            cmd,
            cwd=VMS_DIR,
            env=os.environ.copy()
        )
        if result.returncode != 0:
            raise RuntimeError("QEMU завершился с ошибкой (проверь вывод в консоли)")
        pid = result.pid
        time.sleep(1)
        if not is_process_running(pid):
            raise RuntimeError("VM запустилась, но сразу завершилась")
        return pid
    else:
        cmd = [
            QEMU_CMD,
            "-m", str(ram_mb),
            "-smp", str(cpu),
            "-display", "none",
            "-daemonize",
            "-drive", f"file={abs_image_path},format=qcow2,if=virtio",
            "-netdev", f"user,id=net0,hostfwd=tcp::{ssh_port}-:22",
            "-device", "virtio-net-pci,netdev=net0",
            "-pidfile", pid_file
        ]

        qemu_env = os.environ.copy()
        qemu_env.setdefault("DISPLAY", ":0")
        if "XAUTHORITY" in os.environ:
            qemu_env["XAUTHORITY"] = os.environ["XAUTHORITY"]

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=VMS_DIR,
            env=qemu_env
        )
        if result.returncode != 0:
            raise RuntimeError(f"Ошибка запуска QEMU: {result.stderr}")

        for _ in range(20):
            if os.path.exists(pid_file):
                with open(pid_file) as f:
                    pid = int(f.read().strip())
                return pid
            time.sleep(0.5)

        raise RuntimeError("Не удалось получить PID запущенной VM")


def stop_vm(name, pid):
    if not is_process_running(pid):
        cleanup_pid_file(name)
        return True

    try:
        os.kill(pid, signal.SIGTERM)
        for _ in range(10):
            if not is_process_running(pid):
                cleanup_pid_file(name)
                return True
            time.sleep(0.5)
        os.kill(pid, signal.SIGKILL)
        cleanup_pid_file(name)
        return True
    except Exception as e:
        cleanup_pid_file(name)
        raise RuntimeError(f"Ошибка остановки VM: {e}")


def delete_vm(name, image_path):
    cleanup_pid_file(name)
    if os.path.exists(image_path):
        os.remove(image_path)
