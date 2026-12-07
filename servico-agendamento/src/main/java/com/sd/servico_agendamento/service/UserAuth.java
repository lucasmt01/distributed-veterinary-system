package com.sd.servico_agendamento.service;

import java.util.Map;
import org.springframework.stereotype.Service;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.client.RestTemplate;
import io.grpc.Status;
import lombok.RequiredArgsConstructor;

@Service
@RequiredArgsConstructor
public class UserAuth {
    private final RestTemplate http;
    @Value("${service.usuarios.url}") private String url;
    @Value("${service.internal-token}") private String internalToken;

    public record Actor(long id, String role, String email) {
        public boolean staff() { return role.equals("administrador") || role.equals("recepcionista"); }
    }

    @SuppressWarnings("unchecked")
    public Actor require(String token) {
        if (token == null || token.isBlank()) throw Status.UNAUTHENTICATED.withDescription("Faça login para continuar").asRuntimeException();
        try {
            Map<String,Object> response = http.postForObject(url + "/users/verify-token", Map.of("token", token), Map.class);
            Map<String,Object> payload = (Map<String,Object>) response.get("payload");
            return new Actor(((Number)payload.get("user_id")).longValue(), (String)payload.get("role"), (String)payload.get("email"));
        } catch (org.springframework.web.client.HttpClientErrorException e) {
            throw Status.UNAUTHENTICATED.withDescription("Sessão inválida ou expirada").asRuntimeException();
        } catch (Exception e) {
            throw Status.UNAVAILABLE.withDescription("Serviço de autenticação indisponível").asRuntimeException();
        }
    }

    public void internal(String token) {
        if (!internalToken.equals(token)) throw Status.PERMISSION_DENIED.withDescription("Credencial de serviço inválida").asRuntimeException();
    }
    public void owner(Actor actor, long tutorId) {
        if (actor.id() != tutorId && !actor.staff()) throw Status.PERMISSION_DENIED.withDescription("Acesso negado").asRuntimeException();
    }
}
