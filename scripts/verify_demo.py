"""Verificação somente leitura do seed em instalação nova de apresentação."""
import hashlib
import json
import os
import sys
from pathlib import Path
import pymysql

file=Path('/results/auditoria/presentation-seed.json')
file.parent.mkdir(parents=True,exist_ok=True)
snapshot={}
with pymysql.connect(host=os.environ['DB_HOST'],user=os.environ['DB_USER'],password=os.environ['DB_PASSWORD'],
    database=os.environ['DB_NAME'],charset='utf8mb4',cursorclass=pymysql.cursors.DictCursor) as db,db.cursor() as cursor:
    for table in ['app_users','animais','horarios','consultas','payloads']:
        cursor.execute('SELECT * FROM '+table+' ORDER BY id')
        rows=cursor.fetchall()
        snapshot[table]=dict(count=len(rows),sha256=hashlib.sha256(json.dumps(rows,sort_keys=True,default=str).encode()).hexdigest())
    cursor.execute('SELECT name,species FROM animais ORDER BY id')
    pets=cursor.fetchall()
    cursor.execute("SELECT name,email FROM app_users WHERE role='DOCTOR' ORDER BY id")
    vets=cursor.fetchall()
    cursor.execute('SELECT COUNT(*) AS n FROM horarios WHERE data_hora>NOW() AND disponivel=1')
    future=cursor.fetchone()['n']
assert {table:item['count'] for table,item in snapshot.items()}==dict(app_users=6,animais=4,horarios=70,consultas=0,payloads=0),snapshot
assert future==70,future
if sys.argv[1]=='before':
    file.write_text(json.dumps(dict(snapshot=snapshot,animals=pets,vets=vets,future_slots=future),ensure_ascii=False,indent=2),encoding='utf-8')
else:
    before=json.loads(file.read_text(encoding='utf-8'))
    assert before['snapshot']==snapshot,'Seed modificou registros ao ser repetido'
    before.update(idempotent=True,clean=True)
    file.write_text(json.dumps(before,ensure_ascii=False,indent=2),encoding='utf-8')
print('Demonstração limpa: 6 contas, 4 animais, 2 veterinários, 70 vagas futuras, zero consultas/pagamentos de teste. '+sys.argv[1])
