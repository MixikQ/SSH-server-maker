import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VMS_DIR = os.path.join(BASE_DIR, "vms")
DB_PATH = os.path.join(BASE_DIR, "instances.db")
SSH_PORT_RANGE = (2222, 2299)
DEFAULT_IMAGE_SIZE_GB = 10
QEMU_CMD = "qemu-system-x86_64"
QEMU_IMG_CMD = "qemu-img"

AVAILABLE_OS = {
    "alpine": {
        "image": "alpine.qcow2",
        "size_gb": 10,
        "description": "Alpine Linux (10 ГБ)",
        "ssh_user": "root",
        "ssh_password": "alpine",
        "url": "-"
    },
    "cirros": {
        "image": "cirros-old.qcow2",
        "size_gb": 1,
        "description": "CirrOS 0.5.2 (тестовая, 1 ГБ)",
        "ssh_user": "cirros",
        "ssh_password": "cubswin:)",
        "url": "-"
    }
}


def check_images():
    missing = []
    for os_name, os_info in AVAILABLE_OS.items():
        image_path = os.path.join(VMS_DIR, os_info["image"])
        if not os.path.exists(image_path):
            missing.append(f"{os_name}: {os_info['image']} (можно скачать: {os_info['url']})")

    if missing:
        print("\n" + "="*60)
        print("ВНИМАНИЕ: Отсутствуют образы ОС:")
        for m in missing:
            print(f"  - {m}")
        print("="*60 + "\n")
    else:
        print("Все образы ОС найдены.")
