"""Pagamento indisponível: reservar/cancelar, restaurar e verificar convergência real."""
import json
import os
import sys
import uuid
from pathlib import Path
from test_veterinary import call, eventually, U, A, P, PASSWORD
from audit_retest import database

if os.getenv('AUDIT_ISOLATED') != 'true':
    raise SystemExit('Use somente compose.test.yml no projeto veterinaria-teste')
file=Path('/results/payment-recovery.json')
if sys.argv[1]=='create':
    email='payment-outage.'+uuid.uuid4().hex[:10]+'@example.test'
    call(U,'/users','POST',data=dict(name='Recuperação pagamentos',email=email,password=PASSWORD)).raise_for_status()
    token=call(U,'/users/authenticate','POST',data=dict(email=email,password=PASSWORD)).json()['token']
    animal=call(U,'/animals','POST',token,dict(name='Estrela',species='Gato')).json()['animal']
    vet=call(A,'/api/veterinarios',token=token).json()['veterinarios'][0]['id']
    slots=call(A,f'/api/agendamentos/horarios?veterinarioId={vet}&servico=Vacinação',token=token).json()
    identifiers=[]
    for slot in slots[:2]:
        r=call(A,'/api/agendamentos','POST',token,dict(animalId=animal['id'],veterinarioId=vet,servico='Vacinação',dataHora=slot['dataHora']))
        assert r.status_code==201,r.text
        identifiers.append(r.json()['id'])
    assert len(identifiers)==2
    call(A,f'/api/agendamentos/{identifiers[1]}','DELETE',token).raise_for_status()
    def pending():
        with database() as db,db.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) AS n FROM integration_tasks WHERE consulta_id=%s AND processed=0 AND attempts>0',(identifiers[0],))
            return cursor.fetchone()['n']>0
    eventually(pending)
    for identifier in identifiers:
        assert call(A,f'/api/agendamentos/{identifier}',token=token).json()['pagamentoId']==0
    file.write_text(json.dumps(dict(email=email,consultations=identifiers,created_while_unavailable=True,cancelled_while_unavailable=True,persisted_retry=True),indent=2),encoding='utf-8')
    print('Duas reservas persistiram; uma foi cancelada com pagamentos fora do ar. Tarefa pendente com tentativa comprovada.')
else:
    evidence=json.loads(file.read_text(encoding='utf-8'))
    token=call(U,'/users/authenticate','POST',data=dict(email=evidence['email'],password=PASSWORD)).json()['token']
    active,cancelled=evidence['consultations']
    payment=eventually(lambda:call(A,f'/api/agendamentos/{active}',token=token).json().get('pagamentoId'))
    cancelled_payment=eventually(lambda:call(A,f'/api/agendamentos/{cancelled}',token=token).json().get('pagamentoId'))
    eventually(lambda:call(P,f'/api/payloads/{cancelled_payment}',token=token).json()['status']=='cancelled')
    assert call(P,f'/api/payloads/{payment}',token=token).json()['status']=='pending'
    assert call(P,f'/api/payloads/{payment}/pay','POST',token).status_code==200
    assert call(A,f'/api/agendamentos/{active}',token=token).json()['status']=='AGENDADA'
    call(A,f'/api/agendamentos/{active}','DELETE',token).raise_for_status()
    eventually(lambda:call(P,f'/api/payloads/{payment}',token=token).json()['status']=='refunded')
    evidence.update(recovered=True,pending_payment_recovered=True,cancelled_payment_recovered=True,confirmation_and_refund=True)
    file.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    print('Recuperação confirmada: pagamentos pendente/cancelado, confirmação e estorno coerentes.')
