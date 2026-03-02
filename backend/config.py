import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VMS_DIR = os.path.join(BASE_DIR, "vms")
DB_PATH = os.path.join(BASE_DIR, "instances.db")
SSH_PORT_RANGE = (2222, 2299)          # Диапазон портов для проброса SSH
DEFAULT_IMAGE_SIZE_GB = 5               # Размер диска по умолчанию (ГБ)
QEMU_CMD = "qemu-system-x86_64"
QEMU_IMG_CMD = "qemu-img"

BASE_IMAGE = os.path.join(VMS_DIR, "alpine.qcow2")
if not os.path.exists(BASE_IMAGE):
    print(f"WARNING: базовый образ не найден: {BASE_IMAGE}")
    print("Скачайте образ Alpine nocloud с https://dl-cdn.alpinelinux.org/alpine/v3.19/releases/cloud/nocloud_alpine-3.19.4-x86_64-bios-tiny-r0.qcow2")
    print("и сохраните как alpine.qcow2 в папке vms/")