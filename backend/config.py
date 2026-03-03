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
        "size_gb": 5,
        "description": "Alpine Linux 3.19 (минимальный, 5 ГБ)",
        "ssh_user": "root",
        "ssh_password": None,
        "url": "https://dl-cdn.alpinelinux.org/alpine/v3.19/releases/cloud/nocloud_alpine-3.19.1-x86_64-bios-tiny-r0.qcow2"
    },
    "ubuntu": {
        "image": "ubuntu.qcow2",
        "size_gb": 10,
        "description": "Ubuntu 22.04 LTS (10 ГБ)",
        "ssh_user": "ubuntu",
        "ssh_password": "ubuntu",
        "url": "https://cloud-images.ubuntu.com/releases/22.04/release/ubuntu-22.04-server-cloudimg-amd64.img"
    },
    "debian": {
        "image": "debian.qcow2",
        "size_gb": 10,
        "description": "Debian 12 (10 ГБ)",
        "ssh_user": "debian",
        "ssh_password": "debian",
        "url": "https://cloud.debian.org/images/cloud/bookworm/latest/debian-12-generic-amd64.qcow2"
    },
    "cirros": {
        "image": "cirros.qcow2",
        "size_gb": 1,
        "description": "CirrOS 0.5.2 (тестовая, 1 ГБ)",
        "ssh_user": "cirros",
        "ssh_password": "gocubsgo",
        "url": "https://download.cirros-cloud.net/0.5.2/cirros-0.5.2-x86_64-disk.img"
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