"""Auditoria independente em serviços reais, somente no Compose isolado.

Não apaga registros. Renomeação temporária, revertida em finally, prova rollback do outbox.
"""
import concurrent.futures
import json
import os
import socket
import unittest
import uuid
from pathlib import Path
import pymysql
import requests
from test_veterinary import call, eventually, U, A, P, M, PASSWORD, RecordingResult


def database():
    return pymysql.connect(host=os.getenv('DB_HOST', 'db'), user=os.getenv('DB_USER', 'veterinaria'),
        password=os.environ['DB_PASSWORD'], database=os.getenv('DB_NAME', 'clinica_veterinaria'),
        charset='utf8mb4', autocommit=True, cursorclass=pymysql.cursors.DictCursor)


class IndependentAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.getenv('AUDIT_ISOLATED') != 'true':
            raise RuntimeError('Use o projeto veterinaria-teste com compose.test.yml')
        cls.suffix = uuid.uuid4().hex[:10]
        def login(email):
            return call(U, '/users/authenticate', 'POST', data=dict(email=email, password=PASSWORD)).json()['token']
        cls.admin = login('admin@example.test')
        cls.reception = login('recepcao@example.test')
        cls.doctor = login('helena@example.test')
        cls.people, cls.animals = [], []
        for i, (name, pet, species) in enumerate([('Cecília, auditora', 'Aurora', 'Gato'), ('Bruno Auditor', 'Bento', 'Cachorro')]):
            email = f'auditoria.{cls.suffix}.{i}@example.test'
            call(U, '/users', 'POST', data=dict(name=name, email=email, password=PASSWORD)).raise_for_status()
            auth = call(U, '/users/authenticate', 'POST', data=dict(email=email, password=PASSWORD)).json()
            cls.people.append(auth)
            cls.animals.append(call(U, '/animals', 'POST', auth['token'], dict(name=pet, species=species)).json()['animal'])
        cls.token, cls.other = cls.people[0]['token'], cls.people[1]['token']
        cls.vet = call(A, '/api/veterinarios', token=cls.token).json()['veterinarios'][0]

    def test_01_json_shapes_and_errors(self):
        for base, path, method in [(U, '/users', 'POST'), (U, '/users/authenticate', 'POST'),
            (U, f'/users/{self.people[0]["user"]["id"]}', 'PUT'), (U, '/animals', 'POST'),
            (U, f'/animals/{self.animals[0]["id"]}', 'PUT'), (A, '/api/agendamentos', 'POST'),
            (A, '/api/agendamentos/horarios', 'POST')]:
            for value in ([], 'texto', 42, None):
                with self.subTest(path=path, value=value):
                    r = requests.request(method, base+path, headers={'Authorization':'Bearer '+self.admin,
                        'Content-Type':'application/json'}, data=json.dumps(value), timeout=15)
                    self.assertEqual(r.status_code, 400, r.text)
                    self.assertIn('application/json', r.headers['Content-Type'])
        r = requests.post(U+'/users', data='{', headers={'Content-Type':'application/json'}, timeout=10)
        self.assertEqual(r.status_code, 400)

    def test_02_validation_and_profile(self):
        for change in [dict(email='inválido'), dict(password='curta'), dict(password='á'*40), dict(name='  '),
                       dict(phone='1'*16), dict(crm='1'*21), dict(specialty='x'*101)]:
            data = dict(name='Validação', email=f'validation.{uuid.uuid4().hex}@example.test', password=PASSWORD) | change
            self.assertEqual(call(U, '/users', 'POST', data=data).status_code, 400)
        own_id = self.people[0]['user']['id']
        for change in [dict(name=' '), dict(email='inválido'), dict(phone='x'*16), dict(password='curta')]:
            self.assertEqual(call(U, f'/users/{own_id}', 'PUT', self.token, change).status_code, 400)
        r = call(U, f'/users/{own_id}', 'PUT', self.token, dict(phone='88999990000'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['user']['phone'], '88999990000')
        self.assertNotIn('password_hash', r.text)
        for value in [None, 123, 'a'*100]:
            r = call(U, '/users/authenticate', 'POST', data=dict(email=self.people[0]['user']['email'], password=value))
            self.assertEqual(r.status_code, 401)
            self.assertNotIn('encode', r.text)
        for value in ['INVALID', [], {}, None]:
            self.assertEqual(call(U, f'/users/{own_id}', 'PUT', self.admin, dict(role=value)).status_code, 400)
        injection=call(U,'/users/authenticate','POST',data=dict(email="' OR 1=1 --",password=PASSWORD))
        self.assertEqual(injection.status_code,401)
        self.assertEqual(call(U,'/animals',token=self.token[:-8]+'invalid!').status_code,401)

    def test_03_staff_scope_and_permissions(self):
        for token in [self.admin, self.reception]:
            r = call(U, '/animals', token=token)
            self.assertEqual(r.status_code, 200)
            self.assertTrue(set(a['id'] for a in self.animals).issubset(a['id'] for a in r.json()['animals']))
            r = call(U, f'/animals/{self.animals[1]["id"]}', 'PUT', token, dict(breed='SRD'))
            self.assertEqual(r.status_code, 200, r.text)
        own = call(U, '/animals', token=self.token).json()['animals']
        self.assertTrue(all(a['tutor_id'] == self.people[0]['user']['id'] for a in own))
        self.assertNotIn(self.animals[1]['id'], [a['id'] for a in own])
        self.assertEqual(call(U, '/animals', token=self.doctor).status_code, 403)
        self.assertEqual(call(U, '/users', 'POST', self.reception, dict(name='X', email=f'staff.{self.suffix}@example.test', password=PASSWORD, role='DOCTOR')).status_code, 403)
        self.assertEqual(call(U, f'/users/{self.people[1]["user"]["id"]}', 'DELETE', self.reception).status_code, 403)
        self.assertEqual(call(U, f'/animals/{self.animals[1]["id"]}', 'PUT', self.token, dict(name='Invasão')).status_code, 403)
        self.assertEqual(call(U, '/users', token=self.token).status_code, 403)

    def test_04_invalid_slots_and_booking_types(self):
        payload=dict(veterinarioId=self.vet['id'], servico='Vacinação', dataHora='ontem')
        for when in ['ontem', '2020-01-01T10:00:00', '2027-02-30T10:00:00']:
            self.assertEqual(call(A, '/api/agendamentos/horarios', 'POST', self.reception, payload|dict(dataHora=when)).status_code, 400)
        for value in [None, [], {}, 'abc', 1e100]:
            r=call(A, '/api/agendamentos', 'POST', self.token, dict(animalId=value))
            self.assertEqual(r.status_code, 400, r.text)

    def test_05_concurrent_booking_database_payment_idempotency(self):
        slots=call(A,f'/api/agendamentos/horarios?veterinarioId={self.vet["id"]}&servico=Consulta clínica geral',token=self.token).json()
        self.assertTrue(slots)
        payload=dict(animalId=self.animals[0]['id'], veterinarioId=self.vet['id'], servico='Consulta clínica geral', dataHora=slots[0]['dataHora'])
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            responses=list(pool.map(lambda _:call(A,'/api/agendamentos','POST',self.token,payload), range(2)))
        self.assertEqual(sorted(r.status_code for r in responses),[201,409])
        identifier=next(r.json()['id'] for r in responses if r.status_code==201)
        with database() as db, db.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) AS n FROM consultas WHERE horario_id=%s AND status <> 'CANCELADA'",(slots[0]['id'],))
            self.assertEqual(cursor.fetchone()['n'],1)
        payment=eventually(lambda:call(A,f'/api/agendamentos/{identifier}',token=self.token).json().get('pagamentoId'))
        self.assertEqual(call(P,f'/api/payloads/{payment}/pay','POST',self.other).status_code,403)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            payments=list(pool.map(lambda _:call(P,f'/api/payloads/{payment}/pay','POST',self.token),range(2)))
        self.assertEqual([r.status_code for r in payments],[200,200])
        with database() as db, db.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) AS n FROM payloads WHERE agendamento_id=%s',(identifier,))
            self.assertEqual(cursor.fetchone()['n'],1)
            cursor.execute("SELECT COUNT(*) AS n FROM integration_tasks WHERE consulta_id=%s AND action='CONFIRMADA'",(identifier,))
            self.assertEqual(cursor.fetchone()['n'],1)
        self.assertEqual(call(A,f'/api/agendamentos/{identifier}','DELETE',self.token).status_code,200)
        eventually(lambda:call(P,f'/api/payloads/{payment}',token=self.token).json()['status']=='refunded')
        self.__class__.consultation, self.__class__.payment=identifier,payment
        Path('/results/concurrency.json').write_text(json.dumps(dict(consultation=identifier,slot=slots[0]['id'],responses=[r.status_code for r in responses],active_rows=1,payments=1,confirmations=1)),encoding='utf-8')

    def test_06_email_context_and_recipient(self):
        def complete():
            messages=requests.get(M+'/api/v1/search',params={'query':f'to:{self.people[0]["user"]["email"]}'},timeout=10).json()['messages']
            selected=[m for m in messages if (f'Consulta veterinária #{self.consultation} —' in m['Subject'] or f'Pagamento veterinário #{self.payment} —' in m['Subject'])]
            return selected if len(selected)>=6 else None
        evidence=[]
        captured=eventually(complete)
        self.assertEqual(len(captured),6,'Operações idempotentes não devem criar eventos adicionais neste fluxo normal')
        for message in captured:
            body=requests.get(M+'/api/v1/message/'+message['ID'],timeout=10).json()
            content=body.get('Text','')+' '+body.get('HTML','')
            for value in ['Cecília, auditora','Aurora',self.vet['name'],'Consulta clínica geral','Fortaleza']:
                self.assertIn(value,content)
            self.assertIn(self.people[0]['user']['email'],[to['Address'] for to in body['To']])
            evidence.append(dict(id=message['ID'],subject=message['Subject'],recipient=body['To'],text=body.get('Text','')))
        Path('/results/email-context.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')

    def test_07_schema_and_references(self):
        queries={
            'animal_without_tutor':'SELECT COUNT(*) AS n FROM animais a LEFT JOIN app_users u ON u.id=a.tutor_id WHERE u.id IS NULL',
            'consultation_without_animal':'SELECT COUNT(*) AS n FROM consultas c LEFT JOIN animais a ON a.id=c.animal_id WHERE a.id IS NULL',
            'wrong_tutor':'SELECT COUNT(*) AS n FROM consultas c JOIN animais a ON a.id=c.animal_id WHERE a.tutor_id<>c.tutor_id',
            'payment_without_consultation':'SELECT COUNT(*) AS n FROM payloads p LEFT JOIN consultas c ON c.id=p.agendamento_id WHERE c.id IS NULL',
            'double_booking':"SELECT COUNT(*) AS n FROM (SELECT horario_id FROM consultas WHERE status<>'CANCELADA' GROUP BY horario_id HAVING COUNT(*)>1) x",
            'paid_cancelled':"SELECT COUNT(*) AS n FROM consultas c JOIN payloads p ON p.agendamento_id=c.id WHERE c.status='CANCELADA' AND p.status NOT IN ('cancelled','refunded')"}
        evidence={}
        with database() as db, db.cursor() as cursor:
            for name,query in queries.items():
                cursor.execute(query);evidence[name]=cursor.fetchone()['n'];self.assertEqual(evidence[name],0,name)
            cursor.execute('SELECT TABLE_NAME,COLUMN_NAME,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA=DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL')
            evidence['foreign_keys']=cursor.fetchall()
            cursor.execute('SELECT TABLE_NAME,INDEX_NAME,NON_UNIQUE,COLUMN_NAME FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME,INDEX_NAME,SEQ_IN_INDEX')
            evidence['indexes']=cursor.fetchall()
        Path('/results/schema.json').write_text(json.dumps(evidence,indent=2,default=str),encoding='utf-8')

    def test_08_revoked_session_all_services(self):
        email=f'revogado.{self.suffix}@example.test'
        user=call(U,'/users','POST',data=dict(name='Sessão revogada',email=email,password=PASSWORD)).json()['user']
        token=call(U,'/users/authenticate','POST',data=dict(email=email,password=PASSWORD)).json()['token']
        self.assertEqual(call(U,f'/users/{user["id"]}','DELETE',self.admin).status_code,200)
        for base,path in [(U,'/animals'),(A,'/api/veterinarios'),(A,'/api/agendamentos'),(P,f'/api/payloads/{self.payment}')]:
            self.assertEqual(call(base,path,token=token).status_code,401)

    def test_09_tcp_framing_and_invalid_messages(self):
        for payload in [b'[]\n',b'{\n',b'\xff\n']:
            with socket.create_connection(('usuario-service',5001),timeout=10) as client:
                client.sendall(payload)
                raw=client.makefile('rb').readline()
                self.assertTrue(raw.endswith(b'\n'))
                result=json.loads(raw)
                self.assertEqual(result['code'],400)
                self.assertNotIn('Traceback',result['message'])

    def test_10_roots_and_unknown_routes(self):
        for base,path in [(U,'/'),(U,'/health'),(A,'/'),(A,'/health'),(P,'/'),(P,'/up'),(M,'/')]:
            self.assertEqual(requests.get(base+path,timeout=10).status_code,200)
        for base in [U,A,P]:
            self.assertEqual(call(base,'/rota-inexistente').status_code,404)

    def test_11_user_outbox_rollback(self):
        email=f'rollback.{self.suffix}@example.test'
        temporary='audit_events_'+self.suffix
        with database() as db, db.cursor() as cursor:
            renamed=False
            try:
                cursor.execute(f'RENAME TABLE user_notifications TO {temporary}')
                renamed=True
                r=call(U,'/users','POST',data=dict(name='Rollback isolado',email=email,password=PASSWORD))
                self.assertEqual(r.status_code,400)
                cursor.execute('SELECT COUNT(*) AS n FROM app_users WHERE email=%s',(email,))
                self.assertEqual(cursor.fetchone()['n'],0,'Usuário não deve persistir sem seu evento')
            finally:
                if renamed:
                    cursor.execute(f'RENAME TABLE {temporary} TO user_notifications')


if __name__ == '__main__':
    result=unittest.TextTestRunner(verbosity=2,resultclass=RecordingResult).run(unittest.defaultTestLoader.loadTestsFromTestCase(IndependentAudit))
    Path('/results/audit-integration.json').write_text(json.dumps(dict(total=result.testsRun,passed=result.testsRun-len(result.failures)-len(result.errors),failures=len(result.failures),errors=len(result.errors),records=result.records),ensure_ascii=False,indent=2),encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
