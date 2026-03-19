import sqlite3
import json
from datetime import datetime
from config import DB_PATH


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS instances (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE,
            type TEXT,
            status TEXT,
            created_at TIMESTAMP,
            port INTEGER,
            image_path TEXT,
            pid INTEGER,
            os TEXT,
            cpu INTEGER,
            ram INTEGER,
            disk INTEGER,
            container_id TEXT,
            docker_image TEXT,
            docker_ports TEXT,
            docker_env TEXT,
            lifetime INTEGER,
            expires_at TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()


def add_instance(name, type, status, port=None, image_path=None, pid=None,
                 os=None, cpu=None, ram=None, disk=None,
                 container_id=None, docker_image=None, docker_ports=None, docker_env=None,
                 lifetime=None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    created_at = datetime.now()
    expires_at = None
    if lifetime:
        from datetime import timedelta
        expires_at = created_at + timedelta(seconds=lifetime)
    
    c.execute('''
        INSERT INTO instances (name, type, status, created_at, port, image_path, pid, os, cpu, ram, disk,
                               container_id, docker_image, docker_ports, docker_env, lifetime, expires_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (name, type, status, created_at, port, image_path, pid, os, cpu, ram, disk,
          container_id, docker_image, json.dumps(docker_ports) if docker_ports else None,
          json.dumps(docker_env) if docker_env else None, lifetime, expires_at))
    conn.commit()
    instance_id = c.lastrowid
    conn.close()
    return instance_id


def get_instance(instance_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('SELECT * FROM instances WHERE id = ?', (instance_id,))
    row = c.fetchone()
    conn.close()
    if row:
        return {
            "id": row[0],
            "name": row[1],
            "type": row[2],
            "status": row[3],
            "created_at": row[4],
            "port": row[5],
            "image_path": row[6],
            "pid": row[7],
            "os": row[8] or "",
            "cpu": row[9] or 0,
            "ram": row[10] or 0,
            "disk": row[11] or 0,
            "container_id": row[12],
            "image": row[13],
            "ports": json.loads(row[14]) if row[14] else {},
            "docker_env": json.loads(row[15]) if row[15] else {}
        }
    return None


def get_all_instances():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('SELECT * FROM instances')
    rows = c.fetchall()
    conn.close()
    instances = []
    for row in rows:
        instances.append({
            "id": row[0],
            "name": row[1],
            "type": row[2],
            "status": row[3],
            "created_at": row[4],
            "port": row[5],
            "image_path": row[6],
            "pid": row[7],
            "os": row[8] or "",
            "cpu": row[9] or 0,
            "ram": row[10] or 0,
            "disk": row[11] or 0,
            "container_id": row[12],
            "image": row[13],
            "ports": json.loads(row[14]) if row[14] else {},
            "docker_env": json.loads(row[15]) if row[15] else {}
        })
    return instances


def update_instance_status(instance_id, status, pid=None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    if pid is not None:
        c.execute('UPDATE instances SET status = ?, pid = ? WHERE id = ?', (status, pid, instance_id))
    else:
        c.execute('UPDATE instances SET status = ? WHERE id = ?', (status, instance_id))
    conn.commit()
    conn.close()


def update_instance_port(instance_id, port):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('UPDATE instances SET port = ? WHERE id = ?', (port, instance_id))
    conn.commit()
    conn.close()


def update_instance_container_id(instance_id, container_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('UPDATE instances SET container_id = ? WHERE id = ?', (container_id, instance_id))
    conn.commit()
    conn.close()


def delete_instance(instance_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('DELETE FROM instances WHERE id = ?', (instance_id,))
    conn.commit()
    conn.close()


def get_free_port():
    import socket
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('SELECT port FROM instances WHERE port IS NOT NULL')
    used = {row[0] for row in c.fetchall()}
    conn.close()
    from config import SSH_PORT_RANGE
    for port in range(SSH_PORT_RANGE[0], SSH_PORT_RANGE[1]+1):
        if port not in used:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(1)
            result = sock.connect_ex(('127.0.0.1', port))
            sock.close()
            if result != 0:
                return port
    raise RuntimeError("Нет свободных портов")


def check_and_update_vm_status(instance_id):
    instance = get_instance(instance_id)
    if not instance or instance['status'] != 'starting':
        return instance

    update_instance_status(instance_id, 'running')
    return get_instance(instance_id)


def check_expired_instances():
    """Проверяет и возвращает список истекших инстансов"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        SELECT id, name, type, container_id, pid, image_path 
        FROM instances 
        WHERE expires_at IS NOT NULL AND expires_at < datetime('now', 'localtime')
    ''')
    expired = c.fetchall()
    conn.close()
    
    result = []
    for row in expired:
        result.append({
            "id": row[0],
            "name": row[1],
            "type": row[2],
            "container_id": row[3],
            "pid": row[4],
            "image_path": row[5]
        })
    return result


def delete_expired_instance(instance_id):
    """Удаляет истекший инстанс из базы"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('DELETE FROM instances WHERE id = ?', (instance_id,))
    conn.commit()
    conn.close()
