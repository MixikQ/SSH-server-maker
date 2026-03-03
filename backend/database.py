import sqlite3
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
            port INTEGER UNIQUE,
            image_path TEXT,
            pid INTEGER,
            os TEXT,
            cpu INTEGER,
            ram INTEGER,
            disk INTEGER
        )
    ''')
    conn.commit()
    conn.close()

def add_instance(name, type, status, port, image_path, pid, os, cpu, ram, disk):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    created_at = datetime.now()
    c.execute('''
        INSERT INTO instances (name, type, status, created_at, port, image_path, pid, os, cpu, ram, disk)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (name, type, status, created_at, port, image_path, pid, os, cpu, ram, disk))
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
            "os": row[8],
            "cpu": row[9],
            "ram": row[10],
            "disk": row[11]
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
            "os": row[8],
            "cpu": row[9],
            "ram": row[10],
            "disk": row[11]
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

def delete_instance(instance_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('DELETE FROM instances WHERE id = ?', (instance_id,))
    conn.commit()
    conn.close()

def get_free_port():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('SELECT port FROM instances WHERE port IS NOT NULL')
    used = {row[0] for row in c.fetchall()}
    conn.close()
    from config import SSH_PORT_RANGE
    for port in range(SSH_PORT_RANGE[0], SSH_PORT_RANGE[1]+1):
        if port not in used:
            return port
    raise RuntimeError("Нет свободных портов")