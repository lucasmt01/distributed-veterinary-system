"""Sondas reais para indisponibilidade SMTP/AMQP e persistência.
Orquestração de stop/start é externa e limitada ao projeto Compose.
"""
import hashlib
import json
import os
import sys
import time
import uuid
from pathlib import Path
import pika
import pymysql
import requests

root = Path('/results')
root.mkdir(exist_ok=True)
mode = sys.argv[1]


def record(scenario, detail):
    file=root/'resilience.json'
    results=json.loads(file.read_text(encoding='utf-8')) if file.exists() else []
    results.append(dict(scenario=scenario,status='passed',detail=detail))
    file.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')


def connect():
    return pymysql.connect(host=os.getenv('DB_HOST','db'),user=os.environ['DB_USER'],password=os.environ['DB_PASSWORD'],
                           database=os.environ['DB_NAME'],charset='utf8mb4',cursorclass=pymysql.cursors.DictCursor)


if mode in ('smtp-publish', 'broker-publish'):
    marker = 'probe-' + uuid.uuid4().hex[:12]
    email = marker + '@example.test'
    if mode == 'smtp-publish':
        parameters = pika.ConnectionParameters(host='rabbitmq',credentials=pika.PlainCredentials(os.environ['RABBITMQ_USER'],os.environ['RABBITMQ_PASSWORD']))
        with pika.BlockingConnection(parameters) as connection:
            channel = connection.channel()
            channel.confirm_delivery()
            channel.basic_publish(exchange='notificacoes_exchange',routing_key='sd/notificacoes',
                body=json.dumps(dict(email=email,assunto=marker,mensagem='Teste local de recuperação SMTP')),
                properties=pika.BasicProperties(delivery_mode=2),mandatory=True)
    else:
        response=requests.post(os.environ['API_USUARIOS']+'/users',json=dict(name='Probe broker',email=email,password='ProbeVet123!'),timeout=10)
        response.raise_for_status()
    (root/'probe.json').write_text(json.dumps(dict(marker=marker,email=email,kind=mode)),encoding='utf-8')
    print('Evento persistido:',marker)
elif mode == 'wait-retry':
    parameters=pika.ConnectionParameters(host='rabbitmq',credentials=pika.PlainCredentials(os.environ['RABBITMQ_USER'],os.environ['RABBITMQ_PASSWORD']))
    with pika.BlockingConnection(parameters) as connection:
        channel=connection.channel()
        for _ in range(180):
            count=channel.queue_declare(queue='notificacoes.veterinaria.retry',passive=True).method.message_count
            if count:
                print('Retry SMTP observado:',count,'mensagem(ns)')
                record('smtp-retry-observed','Mensagem retida na fila TTL durante indisponibilidade SMTP')
                break
            time.sleep(0.25)
        else:
            raise SystemExit('Não foi observada mensagem em retry')
elif mode == 'wait-email':
    probe=json.loads((root/'probe.json').read_text(encoding='utf-8'))
    for _ in range(60):
        result=requests.get(os.environ['MAILPIT_URL']+'/api/v1/search',params={'query':'to:'+probe['email']},timeout=5).json()
        if result.get('total',0):
            print('Recuperação confirmada:',probe['marker'])
            record(probe['kind'],dict(marker=probe['marker'],captured=result['total']))
            break
        time.sleep(1)
    else: raise SystemExit('E-mail de recuperação não capturado')
elif mode in ('snapshot','compare'):
    with connect() as connection:
        with connection.cursor() as cursor:
            snapshot={}
            for table in ('app_users','animais','consultas','horarios','payloads'):
                cursor.execute('SELECT * FROM '+table+' ORDER BY id')
                rows=cursor.fetchall()
                snapshot[table]=dict(count=len(rows),sha256=hashlib.sha256(json.dumps(rows,sort_keys=True,default=str).encode()).hexdigest())
    if mode=='snapshot':
        (root/'persistence-before.json').write_text(json.dumps(snapshot,indent=2),encoding='utf-8')
        print('Snapshot salvo:',snapshot)
    else:
        before=json.loads((root/'persistence-before.json').read_text(encoding='utf-8'))
        (root/'persistence-after.json').write_text(json.dumps(snapshot,indent=2),encoding='utf-8')
        if snapshot!=before: raise SystemExit('Dados diferem após reinicialização')
        print('Persistência confirmada: contagens e hashes idênticos em 5 tabelas')
        record('persistence','Contagens e hashes idênticos em cinco tabelas após reiniciar MySQL e serviços')
