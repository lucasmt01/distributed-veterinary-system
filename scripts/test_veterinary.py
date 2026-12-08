"""Integração real HTTP → TCP/gRPC → MySQL → pagamentos → AMQP → SMTP.

Usa contas @example.test únicas; não remove dados nem volumes. Resultado JSON em /results.
"""
import concurrent.futures
import json
import os
import socket
import time
import unittest
import uuid
from datetime import datetime, timedelta
from pathlib import Path
import requests
import pika

U = os.getenv('API_USUARIOS', 'http://usuario-interface:5000')
A = os.getenv('API_AGENDAMENTO', 'http://agendamento-interface:8080')
P = os.getenv('API_PAGAMENTOS', 'http://pagamentos:8000')
M = os.getenv('MAILPIT_URL', 'http://mailpit:8025')
PASSWORD = os.getenv('DEMO_PASSWORD', 'DemoVet123!')


def call(base, path, method='GET', token=None, data=None):
    return requests.request(method, base + path, headers={'Accept': 'application/json', **({'Authorization': 'Bearer ' + token} if token else {})}, json=data, timeout=20)


def eventually(check, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(1)
    raise AssertionError('Condição não confirmada dentro do prazo')


class VeterinaryIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_id = uuid.uuid4().hex[:10]
        cls.email = f'integracao.{cls.run_id}@example.test'
        cls.other_email = f'isolado.{cls.run_id}@example.test'
        cls.tutors = []
        for email in (cls.email, cls.other_email):
            result = call(U, '/users', 'POST', data=dict(name='Tutor teste isolado', email=email, password=PASSWORD, role='PATIENT'))
            result.raise_for_status()
            result = call(U, '/users/authenticate', 'POST', data=dict(email=email, password=PASSWORD))
            result.raise_for_status()
            cls.tutors.append(result.json())
        cls.token = cls.tutors[0]['token']
        cls.other = cls.tutors[1]['token']
        cls.animal = call(U, '/animals', 'POST', cls.token, dict(name='Luna teste', species='Cachorro')).json()['animal']
        cls.foreign = call(U, '/animals', 'POST', cls.other, dict(name='Amora teste', species='Coelho')).json()['animal']
        cls.admin = call(U, '/users/authenticate', 'POST', data=dict(email='admin@example.test', password=PASSWORD)).json()['token']
        cls.catalog = call(A, '/api/veterinarios', token=cls.token).json()
        cls.vet = cls.catalog['veterinarios'][0]['id']
        cls.service = 'Consulta clínica geral'

    def booking(self, **changes):
        slots = call(A, f'/api/agendamentos/horarios?veterinarioId={self.vet}&servico={self.service}', token=self.token).json()
        self.assertTrue(slots, 'Execute o seed para publicar horários futuros')
        return dict(tutorId=self.tutors[0]['user']['id'], animalId=self.animal['id'], veterinarioId=self.vet,
                    servico=self.service, dataHora=slots[0]['dataHora']) | changes

    def test_01_public_registration_and_duplicate(self):
        duplicate = call(U, '/users', 'POST', data=dict(name='Duplicado', email=self.email, password=PASSWORD))
        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(self.tutors[0]['user']['role'], 'tutor')

    def test_02_invalid_login(self):
        self.assertEqual(call(U, '/users/authenticate', 'POST', data=dict(email=self.email, password='incorreta')).status_code, 401)

    def test_03_required_fields_and_public_admin_forbidden(self):
        self.assertEqual(call(U, '/users', 'POST', data=dict(name='Incompleto')).status_code, 400)
        self.assertEqual(call(U, '/users', 'POST', data=dict(name='Admin inválido', email=f'admin.{self.run_id}@example.test', password=PASSWORD, role='ADMIN')).status_code, 403)

    def test_04_multiple_animals_and_edit(self):
        result = call(U, '/animals', 'POST', self.token, dict(name='Nino teste', species='Gato', weight=3.2))
        self.assertEqual(result.status_code, 201)
        identifier = result.json()['animal']['id']
        result = call(U, f'/animals/{identifier}', 'PUT', self.token, dict(breed='SRD', weight=3.4))
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['animal']['weight'], 3.4)
        animals = call(U, '/animals', token=self.token).json()['animals']
        self.assertGreaterEqual(len(animals), 2)
        self.assertTrue(all(a['tutor_id'] == self.tutors[0]['user']['id'] for a in animals))

    def test_05_animal_validation(self):
        for payload in [dict(species='Gato'), dict(name='Animal', species='Gato', weight=-1), dict(name='Animal', species='Gato', birth_date='2099-01-01')]:
            self.assertEqual(call(U, '/animals', 'POST', self.token, payload).status_code, 400)

    def test_06_animal_access_control(self):
        self.assertEqual(call(U, f'/animals/{self.foreign["id"]}', 'PUT', self.token, dict(name='Indevido')).status_code, 403)
        result = call(U, f'/animals?tutor_id={self.foreign["tutor_id"]}', token=self.token).json()['animals']
        self.assertNotIn(self.foreign['id'], [a['id'] for a in result])
        self.assertEqual(call(U, '/animals').status_code, 401)

    def test_07_user_access_control(self):
        self.assertEqual(call(U, f'/users/{self.tutors[1]["user"]["id"]}', 'PUT', self.token, dict(name='Indevido')).status_code, 403)
        self.assertEqual(call(U, f'/users/{self.tutors[0]["user"]["id"]}', 'PUT', self.token, dict(role='ADMIN')).status_code, 403)
        self.assertEqual(call(U, '/users', token=self.token).status_code, 403)

    def test_08_tcp_fragmented_message(self):
        data = (json.dumps(dict(action='health', data={'padding': 'x' * 12000})) + '\n').encode()
        with socket.create_connection(('usuario-service', 5001), timeout=5) as client:
            for offset in range(0, len(data), 127):
                client.sendall(data[offset:offset + 127])
            with client.makefile('rb') as stream:
                self.assertTrue(json.loads(stream.readline())['success'])

    def test_09_catalog_and_slots(self):
        self.assertGreaterEqual(len(self.catalog['veterinarios']), 2)
        self.assertEqual(len(self.catalog['servicos']), 5)
        self.assertEqual(call(A, '/api/servicos', token=self.token).status_code, 200)
        self.assertEqual(call(A, '/api/veterinarios').status_code, 401)
        self.booking()

    def test_10_invalid_booking(self):
        for changes in [dict(animalId=999999999), dict(animalId=self.foreign['id']), dict(veterinarioId=99999999),
                        dict(dataHora='2099-01-01T03:17:00'), dict(servico='Cirurgia inexistente')]:
            self.assertEqual(call(A, '/api/agendamentos', 'POST', self.token, self.booking(**changes)).status_code, 400)
        self.assertEqual(call(A, '/api/agendamentos', 'POST', data=self.booking()).status_code, 401)

    def test_11_concurrent_booking_payment_cancel_and_rebook(self):
        payload = self.booking()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: call(A, '/api/agendamentos', 'POST', self.token, payload), range(2)))
        self.assertEqual(sorted(r.status_code for r in results), [201, 409], [(r.status_code, r.text) for r in results])
        consultation = next(r.json() for r in results if r.status_code == 201)
        identifier = consultation['id']
        payment = eventually(lambda: (r := call(A, f'/api/agendamentos/{identifier}', token=self.token).json()).get('pagamentoId') and r)
        self.assertEqual(call(P, f'/api/payloads/{payment["pagamentoId"]}', token=self.other).status_code, 403)
        record = call(P, f'/api/payloads/{payment["pagamentoId"]}', token=self.token).json()
        self.assertEqual(record['agendamento_id'], identifier)
        self.assertEqual(float(record['total']), 150)
        self.assertEqual(call(P, f'/api/payloads/{payment["pagamentoId"]}/pay', 'POST', self.token).status_code, 200)
        self.assertEqual(call(A, f'/api/agendamentos/{identifier}', token=self.token).json()['status'], 'AGENDADA')
        self.assertEqual(call(A, f'/api/agendamentos/{identifier}', 'DELETE', self.other).status_code, 403)
        self.assertEqual(call(A, f'/api/agendamentos/{identifier}', 'DELETE', self.token).status_code, 200)
        eventually(lambda: call(P, f'/api/payloads/{payment["pagamentoId"]}', token=self.token).json().get('status') == 'refunded')
        self.assertEqual(call(P, f'/api/payloads/{payment["pagamentoId"]}/pay', 'POST', self.token).status_code, 409)
        rebook = call(A, '/api/agendamentos', 'POST', self.token, payload)
        self.assertEqual(rebook.status_code, 201, rebook.text)
        rebook_id = rebook.json()['id']
        rebook_payment = eventually(lambda: call(A, f'/api/agendamentos/{rebook_id}', token=self.token).json().get('pagamentoId'))
        self.assertEqual(call(A, f'/api/agendamentos/{rebook_id}', 'DELETE', self.token).status_code, 200)
        eventually(lambda: call(P, f'/api/payloads/{rebook_payment}', token=self.token).json().get('status') == 'cancelled')
        self.assertEqual(call(A, f'/api/agendamentos/{rebook_id}', 'DELETE', self.token).status_code, 200)
        self.assertEqual(call(A, f'/api/agendamentos/{identifier}', token=self.other).status_code, 403)
        self.assertIn(identifier, [c['id'] for c in call(A, '/api/agendamentos', token=self.token).json()])
        self.assertNotIn(identifier, [c['id'] for c in call(A, '/api/agendamentos', token=self.other).json()])
        self.created_consultation = identifier

    def test_12_status_and_payment_creation_protected(self):
        self.assertEqual(call(P, '/api/payloads', 'POST', self.token, dict(agendamento_id=1,total=1,payment_method='pix_simulado',customer_email=self.email)).status_code, 403)
        self.assertEqual(call(A, '/api/agendamentos/1/status?status=AGENDADA', 'PUT', self.token).status_code, 403)

    def test_13_amqp_smtp_captured_notifications(self):
        def captured():
            result = requests.get(M + '/api/v1/search', params={'query': f'to:{self.email}'}, timeout=5).json()
            return result.get('messages') if result.get('total', 0) >= 4 else None
        messages = eventually(captured)
        subjects = ' '.join(message['Subject'] for message in messages)
        self.assertIn('Consulta veterinária', subjects)
        self.assertIn('Pagamento veterinário', subjects)
        self.assertIn('CANCELADA', subjects)

    def test_14_invalid_amqp_message_dead_letter(self):
        parameters = pika.ConnectionParameters(host='rabbitmq',credentials=pika.PlainCredentials(os.getenv('RABBITMQ_USER','admin'),os.environ['RABBITMQ_PASSWORD']))
        with pika.BlockingConnection(parameters) as connection:
            channel = connection.channel()
            before = channel.queue_declare(queue='notificacoes.veterinaria.dead', durable=True, passive=True).method.message_count
            channel.basic_publish(exchange='notificacoes_exchange', routing_key='sd/notificacoes', body=b'{invalid-json',properties=pika.BasicProperties(delivery_mode=2))
            eventually(lambda: channel.queue_declare(queue='notificacoes.veterinaria.dead', durable=True, passive=True).method.message_count > before)

    def test_15_frontend_http(self):
        result = call(U, '/')
        self.assertEqual(result.status_code, 200)
        self.assertIn('Clínica Viva', result.text)
        self.assertIn('Cadastro', call(U, '/static/app.js').text.replace('cadastro', 'Cadastro'))
        self.assertEqual(call(U, '/static/app.css').status_code, 200)

    def test_16_staff_and_role_management(self):
        email=f'recepcao.{self.run_id}@example.test'
        result=call(U,'/users','POST',self.admin,dict(name='Recepção teste',email=email,password=PASSWORD,role='RECEPTIONIST'))
        self.assertEqual(result.status_code,201)
        identifier=result.json()['user']['id']
        token=call(U,'/users/authenticate','POST',data=dict(email=email,password=PASSWORD)).json()['token']
        self.assertEqual(call(U,f'/animals?tutor_id={self.animal["tutor_id"]}',token=token).status_code,200)
        admin_id=next(u['id'] for u in call(U,'/users',token=self.admin).json()['users'] if u['role']=='administrador')
        self.assertEqual(call(U,f'/users/{admin_id}','PUT',token,dict(name='Indevido')).status_code,403)
        changed=call(U,f'/users/{identifier}','PUT',self.admin,dict(role='DOCTOR'))
        self.assertEqual(changed.status_code,200)
        self.assertEqual(changed.json()['user']['role'],'veterinario')
        self.assertEqual(call(U,'/users',token=token).status_code,403)
        self.assertEqual(call(U,f'/users/{self.animal["tutor_id"]}','PUT',self.admin,dict(role='DOCTOR')).status_code,400)

    def test_17_deactivation_revokes_existing_token(self):
        email=f'inativo.{self.run_id}@example.test'
        created=call(U,'/users','POST',data=dict(name='Tutor inativo teste',email=email,password=PASSWORD)).json()['user']
        token=call(U,'/users/authenticate','POST',data=dict(email=email,password=PASSWORD)).json()['token']
        self.assertEqual(call(U,'/animals',token=token).status_code,200)
        self.assertEqual(call(U,f'/users/{created["id"]}','DELETE',self.admin).status_code,200)
        self.assertEqual(call(U,'/animals',token=token).status_code,401)
        self.assertEqual(call(U,'/users/authenticate','POST',data=dict(email=email,password=PASSWORD)).status_code,401)

    def test_18_staff_publishes_slots(self):
        vet=next(u['id'] for u in call(U,'/users',token=self.admin).json()['users'] if u['email']==f'recepcao.{self.run_id}@example.test')
        when=(datetime.now()+timedelta(days=2)).replace(hour=16,minute=0,second=0,microsecond=0).isoformat()
        payload=dict(veterinarioId=vet,servico='Vacinação',dataHora=when)
        self.assertEqual(call(A,'/api/agendamentos/horarios','POST',self.token,payload).status_code,403)
        created=call(A,'/api/agendamentos/horarios','POST',self.admin,payload)
        self.assertEqual(created.status_code,201,created.text)
        self.assertEqual(call(A,'/api/agendamentos/horarios','POST',self.admin,payload).status_code,409)
        overlapping=payload|dict(dataHora=(datetime.fromisoformat(when)+timedelta(minutes=59)).isoformat())
        self.assertEqual(call(A,'/api/agendamentos/horarios','POST',self.admin,overlapping).status_code,409)
        self.assertIn(created.json()['id'],[h['id'] for h in call(A,f'/api/agendamentos/horarios?veterinarioId={vet}&servico=Vacinação',token=self.token).json()])


    def test_19_internal_api_requires_service_token(self):
        # A API interna de usuários (usada pelo agendamento) não fica aberta ao público
        self.assertEqual(call(U, f'/internal/users/{self.tutors[0]["user"]["id"]}').status_code, 403)
        self.assertEqual(call(U, '/internal/veterinarios', token=self.admin).status_code, 403)

    def test_20_jwt_rs256_validated_locally(self):
        header = json.loads(__import__('base64').urlsafe_b64decode(self.token.split('.')[0] + '=='))
        self.assertEqual(header['alg'], 'RS256')
        forged = self.token[:-4] + ('AAAA' if not self.token.endswith('AAAA') else 'BBBB')
        self.assertEqual(call(A, '/api/agendamentos', token=forged).status_code, 401)
        self.assertEqual(call(A, '/api/agendamentos', token=self.token).status_code, 200)

    def test_21_request_id_propagated(self):
        rid = 'teste' + self.run_id
        response = requests.get(U + '/api/agendamentos', headers={'Authorization': 'Bearer ' + self.token, 'X-Request-ID': rid}, timeout=20)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get('X-Request-ID'), rid)
        self.assertEqual(requests.get(A + '/api/servicos', headers={'Authorization': 'Bearer ' + self.token, 'X-Request-ID': rid}, timeout=20).headers.get('X-Request-ID'), rid)


class RecordingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records = []
    def addSuccess(self, test):
        super().addSuccess(test); self.records.append({'test': test.id(), 'status': 'passed'})
    def addFailure(self, test, err):
        super().addFailure(test, err); self.records.append({'test': test.id(), 'status': 'failed', 'detail': self._exc_info_to_string(err, test)})
    def addError(self, test, err):
        super().addError(test, err); self.records.append({'test': test.id(), 'status': 'error', 'detail': self._exc_info_to_string(err, test)})


if __name__ == '__main__':
    runner = unittest.TextTestRunner(verbosity=2, resultclass=RecordingResult)
    result = runner.run(unittest.defaultTestLoader.loadTestsFromTestCase(VeterinaryIntegration))
    output = Path(os.getenv('RESULTS_DIR', '/results'))
    output.mkdir(parents=True, exist_ok=True)
    (output / 'integration.json').write_text(json.dumps(dict(run_id=getattr(VeterinaryIntegration,'run_id',None),
        total=result.testsRun, passed=result.testsRun-len(result.failures)-len(result.errors), failures=len(result.failures), errors=len(result.errors), records=result.records),ensure_ascii=False,indent=2), encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
