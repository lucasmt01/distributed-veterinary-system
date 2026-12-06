"""Conexão AMQP isolada por publicação; não compartilha canais entre threads."""
import json
import os
import pika
import threading
import time


class RabbitMQPublisher:
    def publish_notification(self, email, assunto, mensagem, db=None):
        from database import SessionLocal
        from models import UserNotification
        event = UserNotification(body=json.dumps(dict(email=email, assunto=assunto, mensagem=mensagem)))
        if db is not None:
            db.add(event)
        else:
            with SessionLocal.session_factory() as session:
                session.add(event)
                session.commit()
        return True

    def start(self):
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        from database import get_db, close_db
        from models import UserNotification
        while True:
            try:
                with get_db() as db:
                    for event in db.query(UserNotification).filter_by(processed=0).order_by(UserNotification.id).limit(20):
                        if not self._send(event.body):
                            break
                        event.processed = 1
                        db.commit()
            except Exception as error:
                print(f'Notificação de usuário pendente: {type(error).__name__}', flush=True)
            finally:
                close_db()
            time.sleep(3)

    def _send(self, body):
        try:
            credentials = pika.PlainCredentials(os.getenv('RABBITMQ_USER', 'admin'), os.getenv('RABBITMQ_PASSWORD', 'admin'))
            parameters = pika.ConnectionParameters(host=os.getenv('RABBITMQ_HOST', 'rabbitmq'), credentials=credentials,
                                                  connection_attempts=2, retry_delay=1, socket_timeout=3,
                                                  blocked_connection_timeout=5)
            with pika.BlockingConnection(parameters) as connection:
                channel = connection.channel()
                channel.exchange_declare(exchange='notificacoes_exchange', exchange_type='topic', durable=True)
                channel.confirm_delivery()
                channel.basic_publish(exchange='notificacoes_exchange', routing_key='sd/notificacoes',
                                      body=body,
                                      properties=pika.BasicProperties(delivery_mode=2, content_type='application/json'), mandatory=True)
            return True
        except Exception as error:
            print(f'Falha ao publicar notificação: {type(error).__name__}', flush=True)
            return False


publisher = RabbitMQPublisher()
