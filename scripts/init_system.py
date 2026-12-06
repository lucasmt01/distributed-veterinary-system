"""Seed idempotente: APIs reais para usuários/animais e horários publicados no MySQL."""
import os
import requests
import pymysql
from datetime import datetime, timedelta

USERS = os.getenv('API_USUARIOS', 'http://usuario-interface:5000')
PASSWORD = os.getenv('DEMO_PASSWORD', 'DemoVet123!')


def seed():
    response = requests.post(USERS + '/users/authenticate', json=dict(email='admin@example.test', password=PASSWORD), timeout=10)
    response.raise_for_status()
    headers = {'Authorization': 'Bearer ' + response.json()['token']}
    specs = [
        ('Marina Almeida', 'tutor@example.test', 'PATIENT', None),
        ('Rafael Monteiro', 'outro.tutor@example.test', 'PATIENT', None),
        ('Dra. Helena Costa', 'helena@example.test', 'DOCTOR', 'Clínica geral e vacinação'),
        ('Dr. André Lima', 'andre@example.test', 'DOCTOR', 'Dermatologia e odontologia'),
        ('Ana Souza', 'recepcao@example.test', 'RECEPTIONIST', None),
    ]
    users_response = requests.get(USERS + '/users', headers=headers, timeout=10)
    users_response.raise_for_status()
    users = {u['email']: u for u in users_response.json()['users']}
    for name, email, role, specialty in specs:
        if email not in users:
            response = requests.post(USERS + '/users', headers=headers, json=dict(name=name, email=email, role=role, password=PASSWORD,
                specialty=specialty, crm='CRMV-DEMO-' + ('01' if 'helena' in email else '02') if role == 'DOCTOR' else None), timeout=15)
            response.raise_for_status()
            users[email] = response.json()['user']
    for email, animals in [('tutor@example.test', [('Luna', 'Cachorro', 'SRD'), ('Nino', 'Gato', 'SRD'), ('Pipoca', 'Ave', 'Calopsita')]),
                          ('outro.tutor@example.test', [('Amora', 'Coelho', 'Mini lop')])]:
        tutor = users[email]['id']
        response = requests.get(USERS + '/animals', params={'tutor_id': tutor}, headers=headers, timeout=10)
        response.raise_for_status()
        existing = {a['name'] for a in response.json()['animals']}
        for name, species, breed in animals:
            if name not in existing:
                response = requests.post(USERS + '/animals', headers=headers, json=dict(tutor_id=tutor, name=name, species=species, breed=breed), timeout=10)
                response.raise_for_status()
    services = ['Consulta clínica geral', 'Vacinação', 'Consulta dermatológica', 'Avaliação odontológica', 'Consulta de retorno']
    connection = pymysql.connect(host=os.getenv('DB_HOST', 'db'), user=os.getenv('DB_USER', 'veterinaria'),
        password=os.environ['DB_PASSWORD'], database=os.getenv('DB_NAME', 'clinica_veterinaria'), charset='utf8mb4')
    try:
        with connection.cursor() as cursor:
            for vet in [users['helena@example.test']['id'], users['andre@example.test']['id']]:
                for days in range(1, 8):
                    for hour, service in zip([9, 10, 11, 14, 15], services):
                        when = (datetime.now() + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)
                        cursor.execute('INSERT INTO horarios(veterinario_id,servico,data_hora,disponivel) VALUES(%s,%s,%s,1) ON DUPLICATE KEY UPDATE id=id', (vet, service, when))
        connection.commit()
    finally:
        connection.close()
    print('Seed concluído: 6 usuários, 4 animais e horários para os próximos 7 dias. Senhas fictícias configuradas por DEMO_PASSWORD.')


if __name__ == '__main__':
    seed()
