import streamlit as st
import requests
import time
from datetime import datetime

st.set_page_config(page_title="VM and Docker Manager", layout="wide")

API_BASE = st.sidebar.text_input("API URL", value="http://localhost:8000")

st.sidebar.markdown("### ⚙️ Настройки")
auto_refresh = st.sidebar.checkbox("Авто-обновление", value=True)
refresh_interval = st.sidebar.slider("Интервал (сек)", min_value=1, max_value=10, value=3)

if "os_list" not in st.session_state:
    st.session_state.os_list = []
if "docker_images" not in st.session_state:
    st.session_state.docker_images = []
if "vms" not in st.session_state:
    st.session_state.vms = []
if "containers" not in st.session_state:
    st.session_state.containers = []
if "last_refresh" not in st.session_state:
    st.session_state.last_refresh = 0
if "last_auto_refresh" not in st.session_state:
    st.session_state.last_auto_refresh = 0


def fetch_os_list():
    try:
        resp = requests.get(f"{API_BASE}/os-list", timeout=5)
        if resp.status_code == 200:
            st.session_state.os_list = resp.json()
    except Exception:
        pass


def fetch_docker_images():
    try:
        resp = requests.get(f"{API_BASE}/docker-images", timeout=5)
        if resp.status_code == 200:
            st.session_state.docker_images = resp.json()
    except Exception:
        pass


def fetch_vms():
    try:
        resp = requests.get(f"{API_BASE}/list", timeout=5)
        if resp.status_code == 200:
            st.session_state.vms = resp.json()
            st.session_state.last_refresh = time.time()
            return True
    except Exception:
        pass
    return False


def fetch_containers():
    try:
        resp = requests.get(f"{API_BASE}/docker/list", timeout=5)
        if resp.status_code == 200:
            st.session_state.containers = resp.json()
            st.session_state.last_refresh = time.time()
            return True
    except Exception:
        pass
    return False


def create_vm(name, os_type, cpu, ram, disk, lifetime):
    payload = {
        "name": name if name else None,
        "os": os_type,
        "cpu": cpu,
        "ram": ram,
        "disk": disk,
        "lifetime": lifetime
    }
    try:
        resp = requests.post(f"{API_BASE}/create", json=payload, timeout=10)
        if resp.status_code == 200:
            st.success(f"VM {resp.json()['name']} создаётся!")
            fetch_vms()
            return True
        else:
            error_detail = resp.json().get("detail", "Неизвестная ошибка")
            st.error(f"Ошибка: {error_detail}")
    except Exception as e:
        st.error(f"Ошибка соединения: {e}")
    return False


def create_container(name, image, ports, env_vars, lifetime):
    payload = {
        "name": name if name else None,
        "image": image,
        "ports": ports,
        "env_vars": env_vars if env_vars else None,
        "lifetime": lifetime
    }
    try:
        resp = requests.post(f"{API_BASE}/docker/create", json=payload, timeout=30)
        if resp.status_code == 200:
            st.success(f"Контейнер {resp.json()['name']} создан!")
            fetch_containers()
            return True
        else:
            error_detail = resp.json().get("detail", "Неизвестная ошибка")
            st.error(f"Ошибка: {error_detail}")
    except Exception as e:
        st.error(f"Ошибка соединения: {e}")
    return False


def perform_vm_action(endpoint, instance_id, action_name):
    try:
        resp = requests.post(f"{API_BASE}{endpoint}", json={"id": instance_id}, timeout=10)
        if resp.status_code == 200:
            st.success(f"{action_name} выполнено")
            fetch_vms()
        else:
            error_detail = resp.json().get("detail", "Неизвестная ошибка")
            st.error(f"Ошибка: {error_detail}")
    except Exception as e:
        st.error(f"Ошибка соединения: {e}")


def perform_docker_action(endpoint, instance_id, action_name):
    try:
        resp = requests.post(f"{API_BASE}{endpoint}", json={"id": instance_id}, timeout=10)
        if resp.status_code == 200:
            st.success(f"{action_name} выполнено")
            fetch_containers()
        else:
            error_detail = resp.json().get("detail", "Неизвестная ошибка")
            st.error(f"Ошибка: {error_detail}")
    except Exception as e:
        st.error(f"Ошибка соединения: {e}")


def get_vm_metrics(vm_id):
    try:
        resp = requests.get(f"{API_BASE}/vm/{vm_id}/metrics", timeout=5)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return None


def get_docker_metrics(container_id):
    try:
        resp = requests.get(f"{API_BASE}/docker/{container_id}/metrics", timeout=5)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return None


def format_uptime(seconds):
    """Форматирует uptime в человекочитаемый вид"""
    if not seconds or seconds < 0:
        return "0s"
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    if hours > 0:
        return f"{hours}ч {minutes}м {secs}с"
    elif minutes > 0:
        return f"{minutes}м {secs}с"
    return f"{secs}с"


def upload_files(container_id, files):
    try:
        resp = requests.post(
            f"{API_BASE}/docker/{container_id}/upload",
            files=[("files", (f.name, f, "application/octet-stream")) for f in files],
            timeout=30
        )
        if resp.status_code == 200:
            result = resp.json()
            st.success(f"Загружено файлов: {len(result['files'])}")
            return True
        else:
            error_detail = resp.json().get("detail", "Неизвестная ошибка")
            st.error(f"Ошибка: {error_detail}")
    except Exception as e:
        st.error(f"Ошибка соединения: {e}")
    return False


def list_container_files(container_id):
    try:
        resp = requests.get(f"{API_BASE}/docker/{container_id}/files", timeout=5)
        if resp.status_code == 200:
            return resp.json().get("files", [])
    except Exception:
        pass
    return []


fetch_os_list()
fetch_docker_images()

st.title("🖥️ VM and Docker Manager")

tabs = st.tabs(["➕ Создать VM", "🐳 Создать контейнер", "📋 Мои VM", "📦 Мои контейнеры"])

with tabs[0]:
    st.header("Создание новой виртуальной машины")

    if not st.session_state.os_list:
        st.warning("Не удалось загрузить список ОС. Проверьте подключение к API.")
    else:
        col1, col2 = st.columns(2)
        with col1:
            name = st.text_input("Имя (оставьте пустым для автогенерации)", key="vm_name")
            os_options = {f"{os['name']} - {os['description']}": os['name'] for os in st.session_state.os_list}
            selected_os_label = st.selectbox("Операционная система", options=list(os_options.keys()), key="vm_os")
            selected_os = os_options[selected_os_label]
            cpu = st.number_input("CPU (ядра)", min_value=1, max_value=8, value=1, key="vm_cpu")
        with col2:
            ram = st.number_input("RAM (МБ)", min_value=256, max_value=16384, value=512, step=256, key="vm_ram")
            disk = st.number_input("Диск (ГБ)", min_value=1, max_value=100, value=5, key="vm_disk")

        lifetime_minutes = st.slider("⏱️ Время жизни (минуты)", min_value=1, max_value=10, value=5, step=1, key="vm_lifetime")
        lifetime_seconds = lifetime_minutes * 60

        if st.button("🚀 Создать VM", type="primary", use_container_width=True, key="create_vm_btn"):
            with st.spinner("Создание VM..."):
                if create_vm(name, selected_os, cpu, ram, disk, lifetime_seconds):
                    st.rerun()

with tabs[1]:
    st.header("Создание Docker контейнера")

    if not st.session_state.docker_images:
        st.warning("Не удалось загрузить список образов. Проверьте подключение к API.")
    else:
        col1, col2 = st.columns(2)
        with col1:
            name = st.text_input("Имя (оставьте пустым для автогенерации)", key="docker_name")
            image_options = {f"{img['name']} - {img['description']}": img['name'] for img in st.session_state.docker_images}
            selected_image_label = st.selectbox("Образ", options=list(image_options.keys()), key="docker_image")
            selected_image = image_options[selected_image_label]

            default_port = next((img['default_port'] for img in st.session_state.docker_images if img['name'] == selected_image), 80)
            if "ubuntu" in selected_image:
                default_port = 22

        with col2:
            host_port = st.number_input("Порт хоста", min_value=1024, max_value=65535, value=8080, key="docker_port")
            container_port = st.number_input("Порт контейнера", min_value=1, max_value=65535, value=default_port if default_port else 80, key="docker_cport")

        lifetime_minutes = st.slider("⏱️ Время жизни (минуты)", min_value=1, max_value=10, value=5, step=1, key="docker_lifetime")
        lifetime_seconds = lifetime_minutes * 60

        if st.button("🐳 Создать контейнер", type="primary", use_container_width=True, key="create_docker_btn"):
            with st.spinner("Создание контейнера..."):
                ports = {str(container_port): host_port}
                if create_container(name, selected_image, ports, None, lifetime_seconds):
                    st.rerun()

with tabs[2]:
    fetch_vms()
    
    col1, col2, col3 = st.columns([1, 1, 2])
    with col1:
        st.metric("Всего VM", len(st.session_state.vms))
    with col2:
        starting = sum(1 for v in st.session_state.vms if v.get('status') == 'starting')
        st.metric("Запускается", starting)
    with col3:
        st.caption(f"Обновлено: {datetime.fromtimestamp(st.session_state.last_refresh).strftime('%H:%M:%S')}")

    st.divider()

    if not st.session_state.vms:
        st.info("Нет созданных VM. Создайте первую на вкладке 'Создать VM'")
    else:
        for vm in st.session_state.vms:
            with st.container():
                status = vm.get('status', 'unknown')
                if status == 'running':
                    status_icon = "🟢"
                    status_text = "Работает"
                elif status == 'starting':
                    status_icon = "🟡"
                    status_text = "Запуск..."
                elif status == 'error':
                    status_icon = "🟠"
                    status_text = "Ошибка"
                else:
                    status_icon = "🔴"
                    status_text = "Остановлена"

                c1, c2, c3, c4, c5 = st.columns([2, 1, 1, 1, 2])

                with c1:
                    st.markdown(f"**{vm['name']}**")
                    st.caption(f"{vm.get('os', 'unknown')} | {vm.get('cpu', 0)} CPU | {vm.get('ram', 0)} MB")

                with c2:
                    st.markdown(f"{status_icon}")
                    st.caption(status_text)

                with c3:
                    st.caption(f"Порт: `{vm.get('port', '—')}`")

                with c4:
                    btn_cols = st.columns(4)
                    if btn_cols[0].button("▶", key=f"vm_start_{vm['id']}"):
                        perform_vm_action("/start", vm['id'], "Запуск")
                        st.rerun()
                    if btn_cols[1].button("⏹", key=f"vm_stop_{vm['id']}"):
                        perform_vm_action("/stop", vm['id'], "Остановка")
                        st.rerun()
                    if btn_cols[2].button("🔄", key=f"vm_restart_{vm['id']}"):
                        perform_vm_action("/restart", vm['id'], "Перезапуск")
                        st.rerun()
                    if btn_cols[3].button("🗑", key=f"vm_delete_{vm['id']}"):
                        perform_vm_action("/delete", vm['id'], "Удаление")
                        st.rerun()

                with c5:
                    if st.button("ℹ️", key=f"vm_info_{vm['id']}"):
                        st.session_state[f"show_vm_info_{vm['id']}"] = not st.session_state.get(f"show_vm_info_{vm['id']}", False)
                    if st.button("📊", key=f"vm_metrics_{vm['id']}", help="Метрики"):
                        st.session_state[f"show_vm_metrics_{vm['id']}"] = not st.session_state.get(f"show_vm_metrics_{vm['id']}", False)

                if st.session_state.get(f"show_vm_info_{vm['id']}", False):
                    with st.expander("Детали", expanded=True):
                        st.json(vm)

                if st.session_state.get(f"show_vm_metrics_{vm['id']}", False) and status == 'running':
                    with st.expander("📊 Метрики", expanded=True):
                        metrics_data = get_vm_metrics(vm['id'])
                        if metrics_data and metrics_data.get('metrics'):
                            m = metrics_data['metrics']

                            mc1, mc2, mc3 = st.columns(3)
                            mc1.metric("⏱️ Uptime", format_uptime(m.get('uptime', 0)))
                            mc2.metric("💻 CPU", f"{m.get('cpu_percent', 0)}%")
                            mc3.metric("🧠 RAM", f"{m.get('ram_mb', 0)} MB")
                        else:
                            st.caption("Метрики недоступны")

                st.divider()

with tabs[3]:
    fetch_containers()
    
    col1, col2, col3 = st.columns([1, 1, 2])
    with col1:
        st.metric("Всего контейнеров", len(st.session_state.containers))
    with col2:
        running = sum(1 for c in st.session_state.containers if c.get('status') == 'running')
        st.metric("Запущено", running)
    with col3:
        st.caption(f"Обновлено: {datetime.fromtimestamp(st.session_state.last_refresh).strftime('%H:%M:%S')}")

    st.divider()

    if not st.session_state.containers:
        st.info("Нет созданных контейнеров. Создайте первый на вкладке 'Создать контейнер'")
    else:
        for container in st.session_state.containers:
            with st.container():
                status = container.get('status', 'unknown')
                if status == 'running':
                    status_icon = "🟢"
                    status_text = "Работает"
                elif status == 'starting':
                    status_icon = "🟡"
                    status_text = "Запуск..."
                else:
                    status_icon = "🔴"
                    status_text = "Остановлен"

                c1, c2, c3, c4, c5 = st.columns([2, 1, 1, 1, 2])

                with c1:
                    st.markdown(f"**{container['name']}**")
                    st.caption(f"{container.get('image', 'unknown')}")

                with c2:
                    st.markdown(f"{status_icon}")
                    st.caption(status_text)

                with c3:
                    ports = container.get('ports', {})
                    port_str = ", ".join([f"{v}:{k}" for k, v in ports.items()]) if ports else "—"
                    st.caption(f"Порты: {port_str}")

                with c4:
                    btn_cols = st.columns(4)
                    if btn_cols[0].button("▶", key=f"docker_start_{container['id']}"):
                        perform_docker_action("/docker/start", container['id'], "Запуск")
                        st.rerun()
                    if btn_cols[1].button("⏹", key=f"docker_stop_{container['id']}"):
                        perform_docker_action("/docker/stop", container['id'], "Остановка")
                        st.rerun()
                    if btn_cols[2].button("🔄", key=f"docker_restart_{container['id']}"):
                        perform_docker_action("/docker/restart", container['id'], "Перезапуск")
                        st.rerun()
                    if btn_cols[3].button("🗑", key=f"docker_delete_{container['id']}"):
                        perform_docker_action("/docker/delete", container['id'], "Удаление")
                        st.rerun()

                with c5:
                    if st.button("ℹ️", key=f"docker_info_{container['id']}"):
                        st.session_state[f"show_docker_info_{container['id']}"] = not st.session_state.get(f"show_docker_info_{container['id']}", False)
                    if st.button("📁", key=f"docker_files_{container['id']}", help="Файлы"):
                        st.session_state[f"show_docker_files_{container['id']}"] = not st.session_state.get(f"show_docker_files_{container['id']}", False)
                    if st.button("📊", key=f"docker_metrics_{container['id']}", help="Метрики"):
                        st.session_state[f"show_docker_metrics_{container['id']}"] = not st.session_state.get(f"show_docker_metrics_{container['id']}", False)

                if st.session_state.get(f"show_docker_info_{container['id']}", False):
                    with st.expander("Детали", expanded=True):
                        st.json(container)

                if st.session_state.get(f"show_docker_metrics_{container['id']}", False) and status == 'running':
                    with st.expander("📊 Метрики", expanded=True):
                        metrics_data = get_docker_metrics(container['id'])
                        if metrics_data and metrics_data.get('metrics'):
                            m = metrics_data['metrics']

                            mc1, mc2, mc3 = st.columns(3)
                            mc1.metric("⏱️ Uptime", format_uptime(m.get('uptime', 0)))
                            mc2.metric("💻 CPU", f"{m.get('cpu_percent', 0)}%")
                            mc3.metric("🧠 RAM", f"{m.get('ram_mb', 0)} MB")
                        else:
                            st.caption("Метрики недоступны")

                if st.session_state.get(f"show_docker_files_{container['id']}", False):
                    with st.expander("📁 Загрузка файлов", expanded=True):
                        uploaded = st.file_uploader(
                            "Загрузить файлы (для nginx: index.html)",
                            type=["html", "css", "js", "png", "jpg", "jpeg", "gif", "json"],
                            key=f"uploader_{container['id']}",
                            accept_multiple_files=True
                        )
                        if st.button("Загрузить", key=f"upload_btn_{container['id']}"):
                            if uploaded:
                                upload_files(container['id'], uploaded)
                                st.rerun()
                        
                        files = list_container_files(container['id'])
                        if files:
                            st.markdown("**Загруженные файлы:**")
                            for f in files:
                                st.write(f"📄 {f}")

                st.divider()

if auto_refresh:
    current_time = time.time()
    if current_time - st.session_state.last_auto_refresh >= refresh_interval:
        st.session_state.last_auto_refresh = current_time
        st.rerun()
