"""Gateway HTTP de usuários/animais; domínio executado pelo serviço TCP."""
import json
import os
import queue
import socket
import requests
from flask import Flask, jsonify, request, render_template, g
from werkzeug.exceptions import HTTPException
from request_context import clean_request_id

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 1048576
SERVICE_ADDRESS = (os.getenv('USER_SERVICE_HOST', 'usuario-service'), int(os.getenv('USER_SERVICE_PORT', '5001')))
MAX_MESSAGE = 1048576


class ConnectionPool:
    """Conexões TCP persistentes com o serviço de usuários (evita um handshake por requisição)."""

    def __init__(self, address, size=8):
        self.address = address
        self.idle = queue.LifoQueue(maxsize=size)

    def _open(self):
        sock = socket.create_connection(self.address, timeout=10)
        return sock, sock.makefile('rb')

    def _discard(self, conn):
        for item in reversed(conn):
            try:
                item.close()
            except OSError:
                pass

    def request(self, message):
        payload = (json.dumps(message) + '\n').encode()
        # 1ª tentativa numa conexão reaproveitada; se o servidor já a tiver fechado
        # (timeout de ociosidade), repete uma vez numa conexão nova.
        for attempt in range(2):
            try:
                conn = self.idle.get_nowait()
                reused = True
            except queue.Empty:
                conn, reused = self._open(), False
            try:
                conn[0].sendall(payload)
                response = conn[1].readline(MAX_MESSAGE + 1)
                if not response:
                    raise ConnectionResetError('conexão encerrada pelo serviço')
                if len(response) > MAX_MESSAGE:
                    raise ValueError('Resposta excede limite')
            except (OSError, ValueError):
                self._discard(conn)
                if reused and attempt == 0:
                    continue
                raise
            try:
                self.idle.put_nowait(conn)
            except queue.Full:
                self._discard(conn)
            return json.loads(response)


pool = ConnectionPool(SERVICE_ADDRESS)


@app.before_request
def assign_request_id():
    # Correlation-id: reaproveita o do cliente (navegador/serviço) ou cria um novo.
    g.request_id = clean_request_id(request.headers.get('X-Request-ID'))


@app.after_request
def expose_request_id(response):
    response.headers['X-Request-ID'] = g.get('request_id', '')
    if request.path != '/health' and not request.path.startswith('/static'):
        print(f'[rid={g.get("request_id")}] {request.method} {request.path} -> {response.status_code}', flush=True)
    return response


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


def send_to_service(action, data=None, **extra):
    try:
        message = dict(action=action, data=data or {}, request_id=g.request_id,
                       token=request.headers.get('Authorization', '').removeprefix('Bearer '), **extra)
        result = pool.request(message)
        result.pop('request_id', None)
        return result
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


# ---- API interna (serviço-a-serviço, exige X-Service-Token) ----------------------
# Agendamento usa estas rotas em vez de ler as tabelas de usuários/animais no banco.
def internal(action, data=None):
    result = send_to_service(action, data, service_token=request.headers.get('X-Service-Token', ''))
    return jsonify(result), 200 if result.get('success') else result.get('code', 400)


@app.get('/internal/users/<int:user_id>')
def internal_user(user_id):
    return internal('internal_get_user', {'user_id': user_id})


@app.get('/internal/booking-context')
def internal_booking_context():
    return internal('internal_booking_context', request.args.to_dict())


@app.get('/internal/veterinarios')
def internal_doctors():
    return internal('internal_list_doctors')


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
                                    headers={'Authorization': request.headers.get('Authorization', ''), 'Accept': 'application/json',
                                             'X-Request-ID': g.request_id}, timeout=20)
        return response.content, response.status_code, {'Content-Type': 'application/json'}
    except requests.RequestException:
        return jsonify(message='Serviço temporariamente indisponível'), 503


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, threaded=True)
