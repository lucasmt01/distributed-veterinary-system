"""Cliente interativo para a apresentação: python veterinaria.py."""
import getpass
import json
import os
import requests

base = os.getenv('API_USUARIOS', 'http://localhost:5000')


def request(path, method='GET', data=None, token=None):
    response = requests.request(method, base + path, json=data,
        headers={'Authorization': 'Bearer ' + token} if token else {}, timeout=20)
    result = response.json()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


if __name__ == '__main__':
    print('Clínica Viva — cliente acadêmico')
    session = request('/users/authenticate', 'POST', dict(email=input('E-mail: '), password=getpass.getpass('Senha: ')))
    token = session.get('token')
    if not token:
        raise SystemExit(1)
    while True:
        print('\n1 Animais | 2 Cadastrar animal | 3 Catálogo | 4 Horários | 5 Agendar | 6 Consultas | 7 Cancelar | 8 Pagamento | 0 Sair')
        choice = input('Opção: ')
        try:
            if choice == '0': break
            elif choice == '1': request('/animals', token=token)
            elif choice == '2': request('/animals', 'POST', dict(name=input('Nome: '), species=input('Espécie: ')), token)
            elif choice == '3': request('/api/veterinarios', token=token)
            elif choice == '4': request('/api/agendamentos/horarios?veterinarioId=' + input('ID veterinário: ') + '&servico=' + input('Serviço (nome do catálogo): '), token=token)
            elif choice == '5': request('/api/agendamentos', 'POST', dict(animalId=int(input('ID animal: ')), veterinarioId=int(input('ID veterinário: ')), servico=input('Serviço: '), dataHora=input('Data/hora ISO do catálogo: ')), token)
            elif choice == '6': request('/api/agendamentos', token=token)
            elif choice == '7': request('/api/agendamentos/' + str(int(input('ID consulta: '))), 'DELETE', token=token)
            elif choice == '8': request('/payments/' + str(int(input('ID pagamento: '))), 'POST' if input('Simular quitação? s/n: ') == 's' else 'GET', token=token)
        except (ValueError, requests.RequestException) as error:
            print('Não foi possível executar:', error)
