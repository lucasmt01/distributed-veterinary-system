"""Outbox de notificações do serviço de usuários.

O evento é gravado na mesma transação do dado de negócio (publish_notification) e um
worker o publica no RabbitMQ depois. O worker é seguro com várias réplicas: cada uma
reserva eventos com SELECT ... FOR UPDATE SKIP LOCKED e um lease (locked_until).
"""
import json
import os
import socket
import threading
import time

import pika
from sqlalchemy import text

from request_context import REQUEST_ID, log

EXCHANGE = 'notificacoes_exchange'
ROUTING_KEY = 'sd/notificacoes'
LEASE_SECONDS = 30
BATCH = 20


class RabbitMQPublisher:
    def __init__(self):
        self.connection = None
        self.channel = None
        self.worker_id = f'{socket.gethostname()}-{os.getpid()}'

    def publish_notification(self, email, assunto, mensagem, db=None):
        from database import SessionLocal
        from models import UserNotification
        rid = REQUEST_ID.get()
        event = UserNotification(body=json.dumps(dict(email=email, assunto=assunto, mensagem=mensagem)),
                                 request_id=None if rid == '-' else rid)
        if db is not None:
            db.add(event)
        else:
            with SessionLocal.session_factory() as session:
                session.add(event)
                session.commit()
        return True

    def start(self):
        threading.Thread(target=self._work, daemon=True, name='outbox').start()

    # ---- reserva (claim) ----------------------------------------------------------
    def _claim(self):
        """Reserva até BATCH eventos pendentes para esta réplica (transação curta)."""
        from database import engine
        with engine.begin() as conn:
            ids = [row[0] for row in conn.execute(text(
                'SELECT id FROM user_notifications '
                'WHERE processed = 0 AND (locked_until IS NULL OR locked_until < NOW()) '
                'ORDER BY id LIMIT :batch FOR UPDATE SKIP LOCKED'), {'batch': BATCH})]
            if not ids:
                return []
            id_list = ','.join(str(int(i)) for i in ids)  # inteiros vindos do próprio banco
            conn.execute(text(f'UPDATE user_notifications SET locked_until = DATE_ADD(NOW(), INTERVAL {LEASE_SECONDS} SECOND) '
                              f'WHERE id IN ({id_list})'))
            return conn.execute(text(f'SELECT id, body, request_id FROM user_notifications WHERE id IN ({id_list}) ORDER BY id')).all()

    def _finish(self, event_id, ok):
        from database import engine
        with engine.begin() as conn:
            if ok:
                conn.execute(text('UPDATE user_notifications SET processed = 1, locked_until = NULL WHERE id = :id'),
                             {'id': event_id})
            else:
                conn.execute(text('UPDATE user_notifications SET attempts = attempts + 1, locked_until = NULL WHERE id = :id'),
                             {'id': event_id})

    def _work(self):
        while True:
            try:
                for event_id, body, request_id in self._claim():
                    token = REQUEST_ID.set(request_id or '-')
                    try:
                        ok = self._send(body, request_id)
                        self._finish(event_id, ok)
                        if not ok:
                            break  # broker indisponível: tenta de novo no próximo ciclo
                        log(f'Notificação de usuário #{event_id} publicada')
                    finally:
                        REQUEST_ID.reset(token)
            except Exception as error:
                log(f'Notificação de usuário pendente: {type(error).__name__}')
            time.sleep(2)

    # ---- AMQP (conexão persistente, só usada pela thread do worker) --------------
    def _channel(self):
        if self.channel is not None and self.channel.is_open and self.connection.is_open:
            return self.channel
        credentials = pika.PlainCredentials(os.getenv('RABBITMQ_USER', 'admin'), os.getenv('RABBITMQ_PASSWORD', 'admin'))
        parameters = pika.ConnectionParameters(host=os.getenv('RABBITMQ_HOST', 'rabbitmq'), credentials=credentials,
                                               heartbeat=30, connection_attempts=2, retry_delay=1, socket_timeout=3,
                                               blocked_connection_timeout=5)
        self.connection = pika.BlockingConnection(parameters)
        self.channel = self.connection.channel()
        self.channel.exchange_declare(exchange=EXCHANGE, exchange_type='topic', durable=True)
        self.channel.confirm_delivery()
        return self.channel

    def _send(self, body, request_id):
        try:
            headers = {'x-request-id': request_id} if request_id else {}
            self._channel().basic_publish(
                exchange=EXCHANGE, routing_key=ROUTING_KEY, body=body, mandatory=True,
                properties=pika.BasicProperties(delivery_mode=2, content_type='application/json',
                                                correlation_id=request_id, headers=headers))
            return True
        except Exception as error:
            log(f'Falha ao publicar notificação: {type(error).__name__}')
            try:
                if self.connection is not None and self.connection.is_open:
                    self.connection.close()
            except Exception:
                pass
            self.connection = self.channel = None
            return False


publisher = RabbitMQPublisher()
