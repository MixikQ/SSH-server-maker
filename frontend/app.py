import streamlit as st
import requests
import time
from datetime import datetime

st.set_page_config(page_title="VM Manager", layout="wide")

API_BASE = st.sidebar.text_input("API URL", value="http://localhost:8000")

st.sidebar.markdown("### ⚙️ Настройки")
auto_refresh = st.sidebar.checkbox("Авто-обновление", value=True)
refresh_interval = st.sidebar.slider("Интервал (сек)", min_value=1, max_value=10, value=3)

if "os_list" not in st.session_state:
    st.session_state.os_list = []
if "instances" not in st.session_state:
    st.session_state.instances = []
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


def fetch_instances():
    try:
        resp = requests.get(f"{API_BASE}/list", timeout=5)
        if resp.status_code == 200:
            st.session_state.instances = resp.json()
            st.session_state.last_refresh = time.time()
            return True
    except Exception:
        pass
    return False


def create_instance(name, os_type, cpu, ram, disk):
    payload = {
        "name": name if name else None,
        "os": os_type,
        "cpu": cpu,
        "ram": ram,
        "disk": disk
    }
    try:
        resp = requests.post(f"{API_BASE}/create", json=payload, timeout=10)
        if resp.status_code == 200:
            st.success(f"VM {resp.json()['name']} создаётся!")
            fetch_instances()
            return True
        else:
            error_detail = resp.json().get("detail", "Неизвестная ошибка")
            st.error(f"Ошибка: {error_detail}")
    except Exception as e:
        st.error(f"Ошибка соединения: {e}")
    return False


def perform_action(endpoint, instance_id, action_name):
    try:
        resp = requests.post(f"{API_BASE}{endpoint}", json={"id": instance_id}, timeout=10)
        if resp.status_code == 200:
            st.success(f"{action_name} выполнено")
            fetch_instances()
        else:
            error_detail = resp.json().get("detail", "Неизвестная ошибка")
            st.error(f"Ошибка: {error_detail}")
    except Exception as e:
        st.error(f"Ошибка соединения: {e}")


fetch_os_list()

st.title("🖥️ VM Manager")

tabs = st.tabs(["➕ Создать VM", "📋 Мои VM"])

with tabs[0]:
    st.header("Создание новой виртуальной машины")

    if not st.session_state.os_list:
        st.warning("Не удалось загрузить список ОС. Проверьте подключение к API.")
    else:
        col1, col2 = st.columns(2)
        with col1:
            name = st.text_input("Имя (оставьте пустым для автогенерации)")
            os_options = {f"{os['name']} - {os['description']}": os['name'] for os in st.session_state.os_list}
            selected_os_label = st.selectbox("Операционная система", options=list(os_options.keys()))
            selected_os = os_options[selected_os_label]
            cpu = st.number_input("CPU (ядра)", min_value=1, max_value=8, value=1)
        with col2:
            ram = st.number_input("RAM (МБ)", min_value=256, max_value=16384, value=512, step=256)
            disk = st.number_input("Диск (ГБ)", min_value=1, max_value=100, value=5)

        if st.button("🚀 Создать VM", type="primary", use_container_width=True):
            with st.spinner("Создание VM..."):
                if create_instance(name, selected_os, cpu, ram, disk):
                    st.rerun()

with tabs[1]:
    col1, col2, col3 = st.columns([1, 1, 2])
    with col1:
        st.metric("Всего VM", len(st.session_state.instances))
    with col2:
        starting = sum(1 for i in st.session_state.instances if i.get('status') == 'starting')
        st.metric("Запускается", starting)
    with col3:
        st.caption(f"Обновлено: {datetime.fromtimestamp(st.session_state.last_refresh).strftime('%H:%M:%S')}")

    st.divider()

    if not st.session_state.instances:
        st.info("Нет созданных VM. Создайте первую на вкладке 'Создать VM'")
    else:
        for inst in st.session_state.instances:
            with st.container():
                status = inst.get('status', 'unknown')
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

                c1, c2, c3, c4, c5, c6 = st.columns([2, 1, 1, 1, 1, 2])

                with c1:
                    st.markdown(f"**{inst['name']}**")
                    st.caption(f"{inst.get('os', 'unknown')}")

                with c2:
                    st.markdown(f"{status_icon}")
                    st.caption(status_text)

                with c3:
                    st.caption(f"Порт: `{inst.get('port', '—')}`")

                with c4:
                    st.caption(f"{inst.get('cpu', 0)} CPU | {inst.get('ram', 0)} MB")

                with c5:
                    btn_cols = st.columns(4)

                    if btn_cols[0].button("▶", key=f"start_{inst['id']}", help="Запустить"):
                        perform_action("/start", inst['id'], "Запуск")
                        st.rerun()

                    if btn_cols[1].button("⏹", key=f"stop_{inst['id']}", help="Остановить"):
                        perform_action("/stop", inst['id'], "Остановка")
                        st.rerun()

                    if btn_cols[2].button("🔄", key=f"restart_{inst['id']}", help="Перезапустить"):
                        perform_action("/restart", inst['id'], "Перезапуск")
                        st.rerun()

                    if btn_cols[3].button("🗑", key=f"delete_{inst['id']}", help="Удалить"):
                        perform_action("/delete", inst['id'], "Удаление")
                        st.rerun()

                with c6:
                    if st.button("ℹ️", key=f"info_{inst['id']}", help="Детали"):
                        st.session_state[f"show_info_{inst['id']}"] = not st.session_state.get(f"show_info_{inst['id']}", False)

                if st.session_state.get(f"show_info_{inst['id']}", False):
                    with st.expander("Детали", expanded=True):
                        st.json(inst)

                st.divider()

    if auto_refresh:
        current_time = time.time()
        if current_time - st.session_state.last_auto_refresh >= refresh_interval:
            st.session_state.last_auto_refresh = current_time
            if fetch_instances():
                st.rerun()
