"""
Serviço de Usuários - Servidor Socket TCP
Gerencia todas as operações relacionadas aos usuários
"""
import socket
import json
import threading
import bcrypt
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hmac
import jwt
import os
import re
from datetime import date
from models import User, UserRole, Animal
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from database import get_db, init_db, close_db
from rabbitmq_publisher import publisher
from request_context import REQUEST_ID, clean_request_id, log

# Configurações
HOST = '0.0.0.0'
PORT = 5001
# RS256: só este serviço tem a chave privada (assina); os demais validam o token
# localmente com a chave pública, sem depender do serviço de usuários a cada requisição.
PRIVATE_KEY = os.environ['JWT_PRIVATE_KEY']
PUBLIC_KEY = os.environ['JWT_PUBLIC_KEY']
JWT_ISSUER = 'servico-usuario'
TOKEN_TTL = timedelta(hours=int(os.getenv('JWT_TTL_HOURS', '2')))
INTERNAL_TOKEN = os.environ['INTERNAL_SERVICE_TOKEN']
# Concorrência limitada: no máximo MAX_WORKERS conexões atendidas ao mesmo tempo.
MAX_WORKERS = int(os.getenv('SOCKET_MAX_WORKERS', '32'))
IDLE_TIMEOUT = 30  # segundos que uma conexão persistente pode ficar ociosa

class UserService:
    """Serviço de gerenciamento de usuários"""

    def __init__(self):
        # Worker do outbox de notificações (seguro com várias réplicas: SKIP LOCKED)
        publisher.start()
    
    def hash_password(self, password):
        """Gera hash da senha"""
        return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    
    def verify_password(self, password, password_hash):
        """Verifica se a senha está correta"""
        if not isinstance(password, str) or not 8 <= len(password.encode('utf-8')) <= 72:
            return False
        return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))

    def validate_optional_fields(self, data):
        for field, limit in (('phone', 15), ('cpf', 14), ('crm', 20), ('specialty', 100)):
            if field in data and data[field] is not None and (not isinstance(data[field], str) or len(data[field]) > limit):
                raise ValueError(f'Campo inválido: {field}')
    
    def generate_token(self, user):
        """Gera token JWT assinado com RS256 (claims suficientes para validação local)"""
        now = datetime.now(timezone.utc)
        payload = {
            'iss': JWT_ISSUER,
            'user_id': user.id,
            'role': user.role.value,
            'email': user.email,
            'name': user.name,
            'iat': now,
            'exp': now + TOKEN_TTL
        }
        return jwt.encode(payload, PRIVATE_KEY, algorithm='RS256')

    def verify_token(self, token):
        """Verifica token JWT; aqui também confere no banco se o usuário segue ativo"""
        try:
            payload = jwt.decode(token, PUBLIC_KEY, algorithms=['RS256'], issuer=JWT_ISSUER)
            db = get_db()
            try:
                user = db.get(User, payload['user_id'])
                if not user or not user.active:
                    return None
                return dict(payload, role=user.role.value, email=user.email, name=user.name)
            finally:
                db.close()
        except jwt.ExpiredSignatureError:
            return None
        except (jwt.InvalidTokenError, KeyError, TypeError):
            return None
    
    def create_user(self, data):
        """Cria um novo usuário"""
        db = get_db()
        try:
            self.validate_optional_fields(data)
            for field in ('name', 'email', 'password'):
                if not isinstance(data.get(field), str) or not data[field].strip():
                    raise ValueError(f'Campo obrigatório: {field}')
            if len(data['name']) > 100 or len(data['email']) > 100 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', data['email']):
                raise ValueError('Nome ou e-mail inválido')
            if not 8 <= len(data['password'].encode('utf-8')) <= 72:
                raise ValueError('A senha deve ter entre 8 e 72 bytes')
            role = str(data.get('role', 'PATIENT')).upper()
            role = {'TUTOR': 'PATIENT', 'VETERINARIO': 'DOCTOR', 'RECEPCIONISTA': 'RECEPTIONIST', 'ADMINISTRADOR': 'ADMIN'}.get(role, role)
            if role not in UserRole.__members__:
                raise ValueError('Perfil inválido')
            data = dict(data, role=role, email=data['email'].strip().lower(), cpf=data.get('cpf') or None)
            # Verificar se CPF ou email já existem
            existing_user = db.query(User).filter(
                or_(User.email == data['email'], User.cpf == data['cpf'] if data['cpf'] else False)
            ).first()
            
            if existing_user:
                return {'success': False, 'message': 'CPF ou email já cadastrados'}
            
            # Criar novo usuário
            password_hash = self.hash_password(data['password'])
            
            user = User(
                name=data['name'],
                cpf=data['cpf'],
                email=data['email'],
                password_hash=password_hash,
                role=UserRole[data['role'].upper()],
                phone=data.get('phone'),
                crm=data.get('crm'),
                specialty=data.get('specialty')
            )
            
            db.add(user)
            publisher.publish_notification(email=user.email, assunto='Bem-vindo à Clínica Veterinária',
                mensagem=f'Olá {user.name}! Sua conta foi criada com sucesso. Você está cadastrado como {user.role.value}.', db=db)
            db.commit()
            db.refresh(user)
            
            return {
                'success': True,
                'message': 'Usuário criado com sucesso',
                'user': user.to_dict()
            }
        except ValueError as e:
            db.rollback()
            return {'success': False, 'message': str(e)}
        except IntegrityError:
            db.rollback()
            return {'success': False, 'message': 'CPF ou email já cadastrados'}
        except Exception as e:
            db.rollback()
            print(f'Falha no cadastro: {type(e).__name__}', flush=True)
            return {'success': False, 'message': 'Não foi possível cadastrar o usuário'}
        finally:
            db.close()
    
    def authenticate(self, data):
        """Autentica um usuário"""
        db = get_db()
        try:
            user = db.query(User).filter(User.email == str(data.get('email', '')).strip().lower()).first()
            
            if not user:
                return {'success': False, 'message': 'Credenciais inválidas'}
            
            if not user.active:
                return {'success': False, 'message': 'Usuário inativo'}
            
            if not self.verify_password(data.get('password'), user.password_hash):
                return {'success': False, 'message': 'Credenciais inválidas'}
            
            token = self.generate_token(user)
            
            return {
                'success': True,
                'message': 'Autenticação realizada com sucesso',
                'token': token,
                'user': user.to_dict()
            }
        except Exception as e:
            print(f'Falha na autenticação: {type(e).__name__}', flush=True)
            return {'success': False, 'message': 'Não foi possível autenticar o usuário', 'code': 503}
        finally:
            db.close()
    
    def get_user(self, user_id):
        """Retorna informações de um usuário"""
        db = get_db()
        try:
            user = db.query(User).filter(User.id == user_id).first()
            
            if not user:
                return {'success': False, 'message': 'Usuário não encontrado'}
            
            return {
                'success': True,
                'user': user.to_dict()
            }
        except Exception as e:
            return {'success': False, 'message': 'Não foi possível buscar o usuário', 'code': 503}
        finally:
            db.close()
    
    def update_user(self, user_id, data):
        """Atualiza informações de um usuário"""
        db = get_db()
        try:
            user = db.query(User).filter(User.id == user_id).first()
            
            if not user:
                return {'success': False, 'message': 'Usuário não encontrado'}

            self.validate_optional_fields(data)
            if 'role' in data and (not isinstance(data['role'], str) or data['role'] not in UserRole.__members__):
                raise ValueError('Perfil inválido')
            if 'name' in data and (not isinstance(data['name'], str) or not data['name'].strip() or len(data['name']) > 100):
                raise ValueError('Nome inválido')
            if 'email' in data:
                if not isinstance(data['email'], str) or len(data['email']) > 100 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', data['email']):
                    raise ValueError('E-mail inválido')
                data['email'] = data['email'].strip().lower()
            if 'phone' in data and data['phone'] is not None and (not isinstance(data['phone'], str) or len(data['phone']) > 15):
                raise ValueError('Telefone inválido')
            if 'password' in data and (not isinstance(data['password'], str) or not 8 <= len(data['password'].encode()) <= 72):
                raise ValueError('Senha inválida')
            
            # Atualizar campos permitidos
            if 'name' in data:
                user.name = data['name']
            if 'email' in data:
                # Verificar se email já existe
                existing = db.query(User).filter(
                    User.email == data['email'],
                    User.id != user_id
                ).first()
                if existing:
                    return {'success': False, 'message': 'Email já cadastrado'}
                user.email = data['email']
            if 'phone' in data:
                user.phone = data['phone']
            if 'password' in data:
                user.password_hash = self.hash_password(data['password'])
            if 'crm' in data:
                user.crm = data['crm']
            if 'specialty' in data:
                user.specialty = data['specialty']
            if 'role' in data:
                if data['role'] != 'PATIENT' and db.query(Animal).filter_by(tutor_id=user.id).first():
                    raise ValueError('Tutor com animais deve manter o perfil de tutor')
                user.role = UserRole[data['role']]
            
            user.updated_at = datetime.utcnow()
            publisher.publish_notification(email=user.email, assunto='Dados Atualizados',
                mensagem=f'Olá {user.name}! Seus dados foram atualizados com sucesso.', db=db)
            db.commit()
            db.refresh(user)
            
            return {
                'success': True,
                'message': 'Usuário atualizado com sucesso',
                'user': user.to_dict()
            }
        except ValueError as e:
            db.rollback()
            return {'success': False, 'message': str(e), 'code': 400}
        except IntegrityError:
            db.rollback()
            return {'success': False, 'message': 'CPF ou e-mail já cadastrados', 'code': 400}
        except Exception as e:
            db.rollback()
            print(f'Falha ao atualizar usuário: {type(e).__name__}', flush=True)
            return {'success': False, 'message': 'Não foi possível atualizar o usuário', 'code': 503}
        finally:
            db.close()
    
    def delete_user(self, user_id):
        """Desativa um usuário (soft delete)"""
        db = get_db()
        try:
            user = db.query(User).filter(User.id == user_id).first()
            
            if not user:
                return {'success': False, 'message': 'Usuário não encontrado'}
            
            # Salvar email antes de desativar
            user_email = user.email
            user_name = user.name
            
            user.active = 0
            publisher.publish_notification(email=user_email, assunto='Conta Desativada',
                mensagem=f'Olá {user_name}! Sua conta foi desativada. Entre em contato com o suporte se precisar de ajuda.', db=db)
            db.commit()
            
            return {
                'success': True,
                'message': 'Usuário desativado com sucesso'
            }
        except Exception as e:
            db.rollback()
            return {'success': False, 'message': 'Não foi possível desativar o usuário', 'code': 503}
        finally:
            db.close()
    
    def list_users(self, filters=None):
        """Lista usuários com filtros opcionais"""
        db = get_db()
        try:
            query = db.query(User)
            
            if filters:
                if 'role' in filters:
                    role = filters['role'].upper()
                    if role not in UserRole.__members__:
                        return {'success': False, 'message': 'Perfil inválido', 'code': 400}
                    query = query.filter(User.role == UserRole[role])
                if 'active' in filters:
                    query = query.filter(User.active == filters['active'])
            
            users = query.all()
            
            return {
                'success': True,
                'users': [user.to_dict() for user in users],
                'count': len(users)
            }
        except Exception as e:
            return {'success': False, 'message': 'Não foi possível listar usuários', 'code': 503}
        finally:
            db.close()
    
    def manage_animals(self, action, data, actor):
        db = get_db()
        try:
            staff = actor['role'] in ('administrador', 'recepcionista')
            if not staff and actor['role'] != 'tutor':
                return {'success': False, 'message': 'Acesso reservado a tutores e equipe administrativa', 'code': 403}
            if action == 'list_animals' and staff and not data.get('tutor_id'):
                animals = db.query(Animal).order_by(Animal.id).all()
                return {'success': True, 'animals': [a.to_dict() for a in animals]}
            if action == 'update_animal' and staff and not data.get('tutor_id'):
                target = db.get(Animal, data.get('animal_id'))
                if not target:
                    return {'success': False, 'message': 'Animal não encontrado', 'code': 404}
                data = dict(data, tutor_id=target.tutor_id)
            tutor_id = int(data.get('tutor_id', actor['user_id'])) if staff else actor['user_id']
            tutor = db.get(User, tutor_id)
            if not tutor or not tutor.active or tutor.role != UserRole.PATIENT:
                return {'success': False, 'message': 'Tutor inválido', 'code': 400}
            if action == 'list_animals':
                animals = db.query(Animal).filter(Animal.tutor_id == tutor_id).all()
                return {'success': True, 'animals': [a.to_dict() for a in animals]}
            animal = db.get(Animal, data.get('animal_id')) if action == 'update_animal' else Animal(tutor_id=tutor_id)
            if not animal:
                return {'success': False, 'message': 'Animal não encontrado', 'code': 404}
            if animal.tutor_id != actor['user_id'] and not staff:
                return {'success': False, 'message': 'Acesso negado ao animal', 'code': 403}
            if action == 'update_animal' and 'tutor_id' in data and int(data['tutor_id']) != animal.tutor_id:
                raise ValueError('Não é permitido transferir o animal')
            for key, limit in (('name', 100), ('species', 40), ('breed', 100), ('sex', 20)):
                if key in data:
                    value = data[key]
                    if not isinstance(value, str) or len(value.strip()) > limit:
                        raise ValueError(f'Campo inválido: {key}')
                    setattr(animal, key, value.strip())
            if not animal.name or not animal.species:
                raise ValueError('Nome e espécie são obrigatórios')
            if 'birth_date' in data:
                animal.birth_date = date.fromisoformat(data['birth_date']) if data['birth_date'] else None
                if animal.birth_date and animal.birth_date > date.today():
                    raise ValueError('Nascimento não pode estar no futuro')
            if 'weight' in data:
                animal.weight = float(data['weight']) if data['weight'] not in (None, '') else None
                if animal.weight is not None and not 0 < animal.weight < 10000:
                    raise ValueError('Peso inválido')
            db.add(animal)
            db.commit()
            return {'success': True, 'animal': animal.to_dict(), 'message': 'Animal salvo com sucesso'}
        except (ValueError, TypeError):
            db.rollback()
            return {'success': False, 'message': 'Dados do animal inválidos. Confira nome, espécie, nascimento e peso.', 'code': 400}
        finally:
            db.close()

    @staticmethod
    def _public_user(user):
        if not user:
            return None
        return {'id': user.id, 'name': user.name, 'email': user.email, 'role': user.role.name,
                'active': bool(user.active), 'specialty': user.specialty, 'crmv': user.crm}

    def handle_internal(self, action, data):
        """API serviço-a-serviço: os outros serviços consultam dados de usuários por aqui,
        nunca lendo as tabelas deste serviço diretamente."""
        db = get_db()
        try:
            if action == 'internal_get_user':
                return {'success': True, 'user': self._public_user(db.get(User, int(data.get('user_id', 0))))}
            if action == 'internal_booking_context':
                animal = db.get(Animal, int(data.get('animal_id', 0)))
                return {'success': True,
                        'tutor': self._public_user(db.get(User, int(data.get('tutor_id', 0)))),
                        'veterinario': self._public_user(db.get(User, int(data.get('veterinario_id', 0)))),
                        'animal': {'id': animal.id, 'name': animal.name, 'tutor_id': animal.tutor_id} if animal else None}
            if action == 'internal_list_doctors':
                doctors = db.query(User).filter(User.role == UserRole.DOCTOR, User.active == 1).order_by(User.name).all()
                return {'success': True, 'veterinarios': [
                    {'id': d.id, 'name': d.name, 'specialty': d.specialty, 'crmv': d.crm} for d in doctors]}
            return {'success': False, 'message': 'Ação interna não reconhecida', 'code': 404}
        except (TypeError, ValueError):
            return {'success': False, 'message': 'Dados inválidos', 'code': 400}
        finally:
            db.close()

    def handle_request(self, request_data):
        """Processa requisição recebida"""
        if not isinstance(request_data, dict):
            return {'success': False, 'message': 'Dados inválidos', 'code': 400}
        action = request_data.get('action')
        data = request_data.get('data', {})
        if not isinstance(data, dict):
            return {'success': False, 'message': 'Dados inválidos', 'code': 400}
        if isinstance(action, str) and action.startswith('internal_'):
            if not hmac.compare_digest(str(request_data.get('service_token', '')), INTERNAL_TOKEN):
                return {'success': False, 'message': 'Credencial de serviço inválida', 'code': 403}
            return self.handle_internal(action, data)
        if action == 'health':
            db = get_db()
            try:
                from sqlalchemy import text
                db.execute(text('SELECT 1'))
                return {'success': True}
            finally:
                db.close()
        actor = self.verify_token(request_data.get('token'))
        if action == 'create_user':
            role = str(data.get('role', 'PATIENT')).upper()
            if role not in ('PATIENT', 'TUTOR') and (not actor or actor['role'] != 'administrador'):
                return {'success': False, 'message': 'Cadastro público permite apenas tutores', 'code': 403}
        elif action not in ('authenticate', 'verify_token'):
            if not actor:
                return {'success': False, 'message': 'Autenticação necessária', 'code': 401}
            staff = actor['role'] in ('administrador', 'recepcionista')
            if action in ('create_animal', 'list_animals', 'update_animal'):
                return self.manage_animals(action, data, actor)
            if action == 'list_users' and not staff:
                return {'success': False, 'message': 'Acesso negado', 'code': 403}
            if action in ('get_user', 'update_user') and data.get('user_id') != actor['user_id'] and not staff:
                return {'success': False, 'message': 'Acesso negado', 'code': 403}
            if action == 'update_user':
                if 'role' in data and actor['role'] != 'administrador':
                    return {'success': False, 'message': 'Apenas a administração pode alterar perfis', 'code': 403}
                if actor['role'] == 'recepcionista' and data.get('user_id') != actor['user_id']:
                    with get_db() as db:
                        target = db.get(User, data.get('user_id'))
                        if not target or target.role != UserRole.PATIENT:
                            return {'success': False, 'message': 'Acesso negado', 'code': 403}
            if action == 'delete_user' and actor['role'] != 'administrador':
                return {'success': False, 'message': 'Acesso negado', 'code': 403}
        
        if action == 'create_user':
            return self.create_user(data)
        elif action == 'authenticate':
            return self.authenticate(data)
        elif action == 'get_user':
            return self.get_user(data.get('user_id'))
        elif action == 'update_user':
            return self.update_user(data.get('user_id'), data)
        elif action == 'delete_user':
            return self.delete_user(data.get('user_id'))
        elif action == 'list_users':
            return self.list_users(data.get('filters'))
        elif action == 'verify_token':
            payload = self.verify_token(data.get('token'))
            if payload:
                return {'success': True, 'payload': payload}
            return {'success': False, 'message': 'Token inválido ou expirado'}
        else:
            return {'success': False, 'message': 'Ação não reconhecida'}

MAX_MESSAGE = 1048576


def _error(exc):
    invalid = isinstance(exc, (ValueError, TypeError, UnicodeError))
    return {'success': False, 'message': 'Requisição inválida' if invalid else 'Serviço temporariamente indisponível',
            'code': 400 if invalid else 503}


def handle_client(client_socket, address, service, slots):
    """Atende uma conexão persistente: várias requisições JSON (uma por linha) na mesma conexão.

    A conexão fica aberta enquanto o cliente (gateway) a reutiliza; após IDLE_TIMEOUT
    segundos sem requisições ela é fechada para liberar o worker.
    """
    try:
        client_socket.settimeout(IDLE_TIMEOUT)
        with client_socket.makefile('rb') as reader:
            while True:
                try:
                    line = reader.readline(MAX_MESSAGE + 1)
                except (socket.timeout, OSError):
                    break  # ocioso ou conexão encerrada pelo cliente
                if not line:
                    break
                token = REQUEST_ID.set('-')
                try:
                    if len(line) > MAX_MESSAGE or not line.endswith(b'\n'):
                        raise ValueError('Mensagem excede o limite')
                    request_data = json.loads(line.decode('utf-8'))
                    if not isinstance(request_data, dict):
                        raise ValueError('Envie um objeto JSON válido')
                    REQUEST_ID.set(clean_request_id(request_data.get('request_id')))
                    log(f"TCP {address[0]} ação={request_data.get('action')}")
                    response = service.handle_request(request_data)
                except Exception as exc:
                    log(f'Falha TCP: {type(exc).__name__}')
                    response = _error(exc)
                finally:
                    close_db()  # sessão SQLAlchemy é por thread; o worker é reutilizado
                response['request_id'] = REQUEST_ID.get()
                REQUEST_ID.reset(token)
                client_socket.sendall((json.dumps(response) + '\n').encode('utf-8'))
    except OSError:
        pass
    finally:
        client_socket.close()
        slots.release()


def start_server():
    """Inicia o servidor socket com um pool limitado de threads"""
    print("Inicializando banco de dados...")
    init_db()

    print(f"Iniciando Serviço de Usuários em {HOST}:{PORT} (máx. {MAX_WORKERS} conexões simultâneas)")
    service = UserService()
    pool = ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix='tcp')
    # O semáforo impede enfileirar conexões além da capacidade do pool.
    slots = threading.BoundedSemaphore(MAX_WORKERS)

    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((HOST, PORT))
    server_socket.listen(128)

    print(f"Servidor rodando em {HOST}:{PORT}", flush=True)

    try:
        while True:
            client_socket, address = server_socket.accept()
            if not slots.acquire(timeout=5):
                # Sobrecarga: responde 503 em vez de criar threads sem limite
                try:
                    client_socket.sendall((json.dumps({'success': False, 'code': 503,
                        'message': 'Serviço de usuários sobrecarregado'}) + '\n').encode('utf-8'))
                finally:
                    client_socket.close()
                continue
            pool.submit(handle_client, client_socket, address, service, slots)
    except KeyboardInterrupt:
        print("Encerrando servidor...")
    finally:
        server_socket.close()
        pool.shutdown(wait=False)
        close_db()


if __name__ == '__main__':
    start_server()
