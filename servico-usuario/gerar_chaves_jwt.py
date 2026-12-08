"""Gera o par de chaves RSA do JWT e imprime os manifestos Kubernetes.

- Secret    veterinaria-jwt        → chave privada (só o serviço de usuários assina tokens)
- ConfigMap veterinaria-jwt-public → chave pública (agendamento e pagamentos validam localmente)

Uso (feito pelo iniciar-k8s.ps1 quando o Secret ainda não existe):
    docker run --rm veterinaria-usuario-service:latest python gerar_chaves_jwt.py | kubectl apply -f -
"""
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
private_pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()).decode()
public_pem = key.public_key().public_bytes(serialization.Encoding.PEM,
                                           serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def block(pem):
    return '\n'.join('    ' + line for line in pem.strip().splitlines())


print(f"""apiVersion: v1
kind: Secret
metadata:
  name: veterinaria-jwt
  namespace: veterinaria
type: Opaque
stringData:
  private.pem: |
{block(private_pem)}
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: veterinaria-jwt-public
  namespace: veterinaria
data:
  public.pem: |
{block(public_pem)}""")
