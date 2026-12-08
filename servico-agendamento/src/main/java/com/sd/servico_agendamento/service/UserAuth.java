package com.sd.servico_agendamento.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.grpc.Status;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.security.KeyFactory;
import java.security.MessageDigest;
import java.security.PublicKey;
import java.security.Signature;
import java.security.spec.X509EncodedKeySpec;
import java.time.Instant;
import java.util.Base64;

/**
 * Autenticação local: o token JWT (RS256) é emitido pelo serviço de usuários e validado
 * aqui só com a chave pública. Se o serviço de usuários cair, quem já tem token continua
 * conseguindo agendar/consultar — ele deixa de ser ponto único de falha.
 *
 * Trade-off: desativar um usuário só passa a valer aqui quando o token expira
 * (JWT_TTL_HOURS no serviço de usuários, 2h por padrão).
 */
@Service
public class UserAuth {
    private static final String ISSUER = "servico-usuario";
    private final ObjectMapper json;
    private final PublicKey publicKey;
    private final byte[] internalToken;

    public UserAuth(ObjectMapper json, @Value("${jwt.public-key}") String publicKeyPem,
                    @Value("${service.internal-token}") String internalToken) throws Exception {
        this.json = json;
        String base64 = publicKeyPem.replaceAll("-----(BEGIN|END) PUBLIC KEY-----", "").replaceAll("\\s", "");
        this.publicKey = KeyFactory.getInstance("RSA").generatePublic(new X509EncodedKeySpec(Base64.getDecoder().decode(base64)));
        this.internalToken = internalToken.getBytes(StandardCharsets.UTF_8);
    }

    public record Actor(long id, String role, String email, String name) {
        public boolean staff() { return role.equals("administrador") || role.equals("recepcionista"); }
    }

    public Actor require(String token) {
        if (token == null || token.isBlank()) {
            throw Status.UNAUTHENTICATED.withDescription("Faça login para continuar").asRuntimeException();
        }
        try {
            String[] parts = token.split("\\.");
            if (parts.length != 3) throw new IllegalArgumentException("formato");
            Base64.Decoder b64 = Base64.getUrlDecoder();
            JsonNode header = json.readTree(b64.decode(parts[0]));
            // Fixa o algoritmo: impede ataques de "alg: none" ou troca para HS256.
            if (!"RS256".equals(header.path("alg").asText())) throw new IllegalArgumentException("alg");
            Signature verifier = Signature.getInstance("SHA256withRSA");
            verifier.initVerify(publicKey);
            verifier.update((parts[0] + "." + parts[1]).getBytes(StandardCharsets.US_ASCII));
            if (!verifier.verify(b64.decode(parts[2]))) throw new IllegalArgumentException("assinatura");
            JsonNode claims = json.readTree(b64.decode(parts[1]));
            if (!ISSUER.equals(claims.path("iss").asText())) throw new IllegalArgumentException("iss");
            if (!claims.hasNonNull("exp") || Instant.now().getEpochSecond() >= claims.get("exp").asLong()) {
                throw new IllegalArgumentException("expirado");
            }
            return new Actor(claims.path("user_id").asLong(), claims.path("role").asText(),
                    claims.path("email").asText(), claims.path("name").asText());
        } catch (Exception e) {
            throw Status.UNAUTHENTICATED.withDescription("Sessão inválida ou expirada").asRuntimeException();
        }
    }

    public void internal(String token) {
        byte[] given = token == null ? new byte[0] : token.getBytes(StandardCharsets.UTF_8);
        if (!MessageDigest.isEqual(internalToken, given)) {
            throw Status.PERMISSION_DENIED.withDescription("Credencial de serviço inválida").asRuntimeException();
        }
    }

    public void owner(Actor actor, long tutorId) {
        if (actor.id() != tutorId && !actor.staff()) {
            throw Status.PERMISSION_DENIED.withDescription("Acesso negado").asRuntimeException();
        }
    }
}
