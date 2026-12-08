package com.sd.servico_agendamento.client;

import com.fasterxml.jackson.databind.JsonNode;
import com.sd.servico_agendamento.config.RequestId;
import io.grpc.Status;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestTemplate;

import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Acesso aos dados de usuários/animais pela API interna do serviço de usuários.
 * O agendamento não lê mais as tabelas app_users/animais: cada serviço é dono do seu banco.
 */
@Component
@Slf4j
public class UsuariosClient {
    private final RestTemplate http;
    private final String url;
    private final String token;
    /** Último catálogo de veterinários obtido: usado se o serviço de usuários estiver fora. */
    private final AtomicReference<List<Map<String, Object>>> lastDoctors = new AtomicReference<>();

    public UsuariosClient(RestTemplate http, @Value("${service.usuarios.url}") String url,
                          @Value("${service.internal-token}") String token) {
        this.http = http;
        this.url = url;
        this.token = token;
    }

    public record Pessoa(long id, String name, String email, String role, boolean active) {}
    public record Animal(long id, String name, long tutorId) {}
    public record BookingContext(Pessoa tutor, Pessoa veterinario, Animal animal) {}

    private HttpHeaders headers() {
        var h = new HttpHeaders();
        h.set("X-Service-Token", token);
        if (RequestId.current() != null) h.set(RequestId.HEADER, RequestId.current());
        return h;
    }

    private JsonNode get(String path) {
        try {
            return http.exchange(url + path, HttpMethod.GET, new HttpEntity<>(headers()), JsonNode.class).getBody();
        } catch (Exception e) {
            log.warn("Serviço de usuários indisponível: {}", e.getClass().getSimpleName());
            throw Status.UNAVAILABLE.withDescription("Serviço de usuários indisponível. Tente novamente.").asRuntimeException();
        }
    }

    private static Pessoa pessoa(JsonNode n) {
        if (n == null || n.isNull()) return null;
        return new Pessoa(n.path("id").asLong(), n.path("name").asText(), n.path("email").asText(),
                n.path("role").asText(), n.path("active").asBoolean());
    }

    /** Uma única chamada traz tutor, veterinário e animal para validar o agendamento. */
    public BookingContext bookingContext(long tutorId, long animalId, long veterinarioId) {
        JsonNode body = get("/internal/booking-context?tutor_id=" + tutorId + "&animal_id=" + animalId + "&veterinario_id=" + veterinarioId);
        JsonNode a = body.path("animal");
        Animal animal = a.isMissingNode() || a.isNull() ? null : new Animal(a.path("id").asLong(), a.path("name").asText(), a.path("tutor_id").asLong());
        return new BookingContext(pessoa(body.get("tutor")), pessoa(body.get("veterinario")), animal);
    }

    public Pessoa usuario(long id) {
        return pessoa(get("/internal/users/" + id).get("user"));
    }

    @SuppressWarnings("unchecked")
    public List<Map<String, Object>> veterinarios() {
        try {
            JsonNode body = get("/internal/veterinarios");
            List<Map<String, Object>> doctors = new com.fasterxml.jackson.databind.ObjectMapper()
                    .convertValue(body.path("veterinarios"), List.class);
            lastDoctors.set(doctors);
            return doctors;
        } catch (RuntimeException e) {
            // Degradação graciosa: mostra o último catálogo conhecido em vez de falhar.
            List<Map<String, Object>> cached = lastDoctors.get();
            if (cached != null) return cached;
            throw e;
        }
    }
}
