"""Gateway HTTP de usuários/animais; domínio executado pelo serviço TCP."""
import json
import os
import socket
import requests
from flask import Flask, jsonify, request, render_template
from werkzeug.exceptions import HTTPException

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 1048576


@app.before_request
def validate_json_body():
    if request.method in ('POST', 'PUT') and request.path.startswith(('/users', '/animals')):
        if not isinstance(request.get_json(), dict):
            return jsonify(success=False, message='Envie um objeto JSON válido'), 400


@app.errorhandler(HTTPException)
def http_error(error):
    messages = {400: 'Requisição inválida', 404: 'Rota inexistente', 405: 'Método não permitido',
                413: 'Requisição excede o limite', 415: 'Envie dados em JSON'}
    return jsonify(success=False, message=messages.get(error.code, 'Não foi possível concluir a requisição')), error.code


def send_to_service(action, data=None):
    try:
        host = os.getenv('USER_SERVICE_HOST', 'usuario-service')
        with socket.create_connection((host, int(os.getenv('USER_SERVICE_PORT', '5001'))), timeout=10) as client:
            message = dict(action=action, data=data or {}, token=request.headers.get('Authorization', '').removeprefix('Bearer '))
            client.sendall((json.dumps(message) + '\n').encode())
            with client.makefile('rb') as stream:
                response = stream.readline(1048577)
            if len(response) > 1048576:
                raise ValueError('Resposta excede limite')
            return json.loads(response)
    except (OSError, ValueError):
        return dict(success=False, message='Serviço de usuários indisponível', code=503)


def respond(action, data=None, success=200, failure=400):
    result = send_to_service(action, data)
    return jsonify(result), success if result.get('success') else result.get('code', failure)


@app.get('/')
def home():
    return render_template('index.html')


@app.get('/health')
def health():
    return respond('health', failure=503)


@app.post('/users')
def create_user():
    return respond('create_user', request.get_json(), success=201)


@app.post('/users/authenticate')
def authenticate():
    return respond('authenticate', request.get_json(), failure=401)


@app.post('/users/verify-token')
def verify_token():
    return respond('verify_token', request.get_json(), failure=401)


@app.route('/users/<int:user_id>', methods=['GET', 'PUT', 'DELETE'])
def user(user_id):
    data = request.get_json(silent=True) or {}
    data['user_id'] = user_id
    return respond({'GET': 'get_user', 'PUT': 'update_user', 'DELETE': 'delete_user'}[request.method], data)


@app.get('/users')
def users():
    return respond('list_users', {'filters': request.args.to_dict()})


@app.route('/animals', methods=['GET', 'POST'])
def animals():
    return respond('list_animals' if request.method == 'GET' else 'create_animal',
                   request.args.to_dict() if request.method == 'GET' else request.get_json(),
                   success=200 if request.method == 'GET' else 201)


@app.put('/animals/<int:animal_id>')
def update_animal(animal_id):
    data = request.get_json()
    data['animal_id'] = animal_id
    return respond('update_animal', data)


@app.route('/api/<path:path>', methods=['GET', 'POST', 'PUT', 'DELETE'])
def scheduling_proxy(path):
    if not (path == 'agendamentos' or path.startswith('agendamentos/') or path in ('veterinarios', 'servicos')):
        return jsonify(message='Rota inexistente'), 404
    return proxy(os.getenv('AGENDAMENTO_URL', 'http://agendamento:8080') + '/api/' + path)


@app.route('/payments/<int:payment_id>', methods=['GET', 'POST'])
def payment(payment_id):
    suffix = '/pay' if request.method == 'POST' else ''
    return proxy(os.getenv('PAGAMENTOS_URL', 'http://pagamentos:8000') + f'/api/payloads/{payment_id}' + suffix)


def proxy(url):
    try:
        response = requests.request(request.method, url, params=request.args, json=request.get_json(silent=True),
                                    headers={'Authorization': request.headers.get('Authorization', ''), 'Accept': 'application/json'}, timeout=20)
        return response.content, response.status_code, {'Content-Type': 'application/json'}
    except requests.RequestException:
        return jsonify(message='Serviço temporariamente indisponível'), 503


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, threaded=True)
