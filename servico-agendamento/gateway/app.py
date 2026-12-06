"""Gateway HTTP Python → servidor gRPC Java. Sem acesso direto ao banco."""
import json
import os
import grpc
from flask import Flask, request, jsonify
from werkzeug.exceptions import HTTPException
import agendamento_pb2 as pb
import agendamento_pb2_grpc as rpc

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 1048576
channel = grpc.insecure_channel(os.getenv('GRPC_TARGET', 'agendamento:9090'))
client = rpc.AgendamentoServiceStub(channel)


@app.get('/')
def root():
    return jsonify(servico='Agendamento veterinário', mensagem='API sem interface gráfica. Use a aplicação Clínica Viva.',
                   health='/health', endpoints=['/api/veterinarios', '/api/servicos', '/api/agendamentos'])


@app.before_request
def validate_json_body():
    if request.method == 'POST' and not isinstance(request.get_json(), dict):
        return jsonify(message='Envie um objeto JSON válido'), 400


@app.errorhandler(HTTPException)
def http_error(error):
    return jsonify(message={400:'Requisição inválida',404:'Rota inexistente',405:'Método não permitido',
                            413:'Requisição excede o limite',415:'Envie dados em JSON'}.get(error.code,'Falha na requisição')), error.code


def token():
    return request.headers.get('Authorization', '').removeprefix('Bearer ')


def consultation(result):
    return dict(id=result.id, tutorId=result.tutor_id, animalId=result.animal_id,
                veterinarioId=result.veterinario_id, servico=result.servico, dataHora=result.data_hora,
                status=result.status, pagamentoId=result.pagamento_id, pagamentoStatus=result.pagamento_status)


@app.get('/health')
def health():
    try:
        grpc.channel_ready_future(channel).result(timeout=2)
        return jsonify(ready=True)
    except grpc.FutureTimeoutError:
        return jsonify(ready=False), 503


@app.route('/api/agendamentos', methods=['GET', 'POST'])
def appointments():
    if request.method == 'GET':
        result = client.ListarConsultas(pb.ListarConsultasRequest(token=token()), timeout=15)
        return jsonify([consultation(c) for c in result.consultas])
    data = request.get_json()
    if not isinstance(data, dict):
        return jsonify(message='Dados inválidos'), 400
    result = client.AgendarConsulta(pb.AgendarConsultaRequest(token=token(), tutor_id=int(data.get('tutorId', 0)),
        animal_id=int(data.get('animalId', 0)), veterinario_id=int(data.get('veterinarioId', 0)),
        servico=data.get('servico', ''), data_hora=data.get('dataHora', '')), timeout=15)
    return jsonify(consultation(result)), 201


@app.route('/api/agendamentos/<int:identifier>', methods=['GET', 'DELETE'])
def appointment(identifier):
    result = (client.ConsultarStatus(pb.ConsultarStatusRequest(consulta_id=identifier, token=token()), timeout=15)
              if request.method == 'GET' else
              client.CancelarConsulta(pb.CancelarConsultaRequest(consulta_id=identifier, token=token()), timeout=15))
    return jsonify(consultation(result))


@app.put('/api/agendamentos/<int:identifier>/status')
def status(identifier):
    result = client.AtualizarStatusConsulta(pb.AtualizarStatusRequest(consulta_id=identifier,
        novo_status=request.args.get('status', ''), service_token=request.headers.get('X-Service-Token', '')), timeout=15)
    return jsonify(consultation(result))


@app.get('/api/agendamentos/horarios')
def slots():
    result = client.ListarHorariosDisponiveis(pb.ListarHorariosRequest(token=token(),
        veterinario_id=int(request.args.get('veterinarioId', 0)), servico=request.args.get('servico', '')), timeout=15)
    return jsonify([dict(id=h.id, veterinarioId=h.veterinario_id, dataHora=h.data_hora, disponivel=h.disponivel) for h in result.disponiveis])


@app.post('/api/agendamentos/horarios')
def publish_slot():
    data = request.get_json()
    result = client.PublicarHorario(pb.PublicarHorarioRequest(token=token(), veterinario_id=int(data.get('veterinarioId', 0)),
        servico=data.get('servico', ''), data_hora=data.get('dataHora', '')), timeout=15)
    return jsonify(id=result.id, veterinarioId=result.veterinario_id, dataHora=result.data_hora, disponivel=result.disponivel), 201


@app.get('/api/veterinarios')
@app.get('/api/servicos')
def catalog():
    result = client.ListarCatalogo(pb.ListarConsultasRequest(token=token()), timeout=15)
    return jsonify(json.loads(result.json))


@app.errorhandler(grpc.RpcError)
def rpc_error(error):
    codes = {grpc.StatusCode.UNAUTHENTICATED: 401, grpc.StatusCode.PERMISSION_DENIED: 403,
             grpc.StatusCode.NOT_FOUND: 404, grpc.StatusCode.INVALID_ARGUMENT: 400,
             grpc.StatusCode.ALREADY_EXISTS: 409, grpc.StatusCode.FAILED_PRECONDITION: 409,
             grpc.StatusCode.UNAVAILABLE: 503, grpc.StatusCode.DEADLINE_EXCEEDED: 503}
    return jsonify(message=error.details() or 'Falha no agendamento'), codes.get(error.code(), 500)


@app.errorhandler(ValueError)
@app.errorhandler(TypeError)
def invalid(error):
    return jsonify(message='Dados inválidos'), 400


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080, threaded=True)
