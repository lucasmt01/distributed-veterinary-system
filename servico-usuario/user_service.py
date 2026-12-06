"""
Serviço de Usuários - Servidor Socket TCP
Gerencia todas as operações relacionadas aos usuários
"""
import socket
import json
import threading
import bcrypt
from datetime import datetime, timedelta
import jwt
import os
import re
from datetime import date
from models import User, UserRole, Animal
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from database import get_db, init_db, close_db
from rabbitmq_publisher import publisher

# Configurações
HOST = '0.0.0.0'
PORT = 5001
SECRET_KEY = os.environ['JWT_SECRET']

class UserService:
    """Serviço de gerenciamento de usuários"""
    
    def __init__(self):
        self.secret_key = SECRET_KEY
        # Conectar ao RabbitMQ
        publisher.start()
        # Uma conexão por publicação: Pika BlockingConnection não é thread-safe.
    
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
    
    def generate_token(self, user_id, role):
        """Gera token JWT"""
        payload = {
            'user_id': user_id,
            'role': role,
            'exp': datetime.utcnow() + timedelta(hours=24)
        }
        return jwt.encode(payload, self.secret_key, algorithm='HS256')
    
    def verify_token(self, token):
        """Verifica token JWT"""
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=['HS256'])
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
            
            token = self.generate_token(user.id, user.role.value)
            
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

    def handle_request(self, request_data):
        """Processa requisição recebida"""
        if not isinstance(request_data, dict):
            return {'success': False, 'message': 'Dados inválidos', 'code': 400}
        action = request_data.get('action')
        data = request_data.get('data', {})
        if not isinstance(data, dict):
            return {'success': False, 'message': 'Dados inválidos', 'code': 400}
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

def handle_client(client_socket, address, service):
    """Gerencia conexão com um cliente"""
    print(f"Nova conexão de {address}")
    try:
        client_socket.settimeout(10)
        # Receber dados do cliente
        data = b''
        while True:
            chunk = client_socket.recv(4096)
            if not chunk:
                break
            data += chunk
            if len(data) > 1048576:
                raise ValueError('Mensagem excede o limite')
            if b'\n' in data:
                break
        
        if data:
            # Decodificar mensagem
            message = data.split(b'\n', 1)[0].decode('utf-8')
            request_data = json.loads(message)
            if not isinstance(request_data, dict):
                raise ValueError('Envie um objeto JSON válido')
            
            print(f"Requisição recebida: {request_data.get('action')}")
            
            # Processar requisição
            response = service.handle_request(request_data)
            
            # Enviar resposta
            response_json = json.dumps(response) + '\n'
            client_socket.sendall(response_json.encode('utf-8'))
            print(f"Resposta enviada para {address}")
    except Exception as e:
        print(f"Falha TCP: {type(e).__name__}", flush=True)
        invalid = isinstance(e, (ValueError, TypeError, UnicodeError))
        error_response = json.dumps({'success': False, 'message': 'Requisição inválida' if invalid else 'Serviço temporariamente indisponível', 'code': 400 if invalid else 503}) + '\n'
        try:
            client_socket.sendall(error_response.encode('utf-8'))
        except OSError:
            pass
    finally:
        client_socket.close()

def start_server():
    """Inicia o servidor socket"""
    print("Inicializando banco de dados...")
    init_db()
    
    print(f"Iniciando Serviço de Usuários em {HOST}:{PORT}")
    service = UserService()
    
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((HOST, PORT))
    server_socket.listen(5)
    
    print(f"Servidor rodando em {HOST}:{PORT}")
    print("Aguardando conexões...")
    
    try:
        while True:
            client_socket, address = server_socket.accept()
            client_thread = threading.Thread(
                target=handle_client,
                args=(client_socket, address, service)
            )
            client_thread.daemon = True
            client_thread.start()
    except KeyboardInterrupt:
        print("\nEncerrando servidor...")
    finally:
        server_socket.close()
        close_db()

if __name__ == '__main__':
    start_server()
