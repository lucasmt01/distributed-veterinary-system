"""Leitura final de consistência e eventos pendentes, sem alterar dados."""
import json
import os
from pathlib import Path
import pymysql

checks={
 'animals_without_tutor':'SELECT COUNT(*) AS n FROM animais a LEFT JOIN app_users u ON u.id=a.tutor_id WHERE u.id IS NULL',
 'appointments_without_animal':'SELECT COUNT(*) AS n FROM consultas c LEFT JOIN animais a ON a.id=c.animal_id WHERE a.id IS NULL',
 'wrong_tutor':'SELECT COUNT(*) AS n FROM consultas c JOIN animais a ON a.id=c.animal_id WHERE a.tutor_id<>c.tutor_id',
 'payments_without_appointment':'SELECT COUNT(*) AS n FROM payloads p LEFT JOIN consultas c ON c.id=p.agendamento_id WHERE c.id IS NULL',
 'duplicate_active':"SELECT COUNT(*) AS n FROM (SELECT horario_id FROM consultas WHERE status<>'CANCELADA' GROUP BY horario_id HAVING COUNT(*)>1) x",
 'cancelled_payment_pending':"SELECT COUNT(*) AS n FROM consultas c JOIN payloads p ON p.agendamento_id=c.id WHERE c.status='CANCELADA' AND p.status NOT IN ('cancelled','refunded')",
 'user_events_pending':'SELECT COUNT(*) AS n FROM user_notifications WHERE processed=0',
 'appointment_tasks_pending':'SELECT COUNT(*) AS n FROM integration_tasks WHERE processed=0',
 'payment_events_pending':'SELECT COUNT(*) AS n FROM payment_events WHERE processed=0'}
result={'counts':{},'checks':{}}
with pymysql.connect(host=os.environ['DB_HOST'],user=os.environ['DB_USER'],password=os.environ['DB_PASSWORD'],
 database=os.environ['DB_NAME'],charset='utf8mb4',cursorclass=pymysql.cursors.DictCursor) as db,db.cursor() as cursor:
 for table in ['app_users','animais','consultas','horarios','payloads']:
  cursor.execute('SELECT COUNT(*) AS n FROM '+table);result['counts'][table]=cursor.fetchone()['n']
 for name,query in checks.items():
  cursor.execute(query);result['checks'][name]=cursor.fetchone()['n']
file=Path('/results/auditoria/final-state.json');file.parent.mkdir(parents=True,exist_ok=True)
file.write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
assert all(value==0 for value in result['checks'].values()),'Existem pendências ou inconsistências'
