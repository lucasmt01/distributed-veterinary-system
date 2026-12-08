package com.sd.servico_agendamento.client;

import com.fasterxml.jackson.databind.JsonNode;
import com.sd.servico_agendamento.config.RequestId;
import com.sd.servico_agendamento.dto.PagamentoRequestDTO;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.*;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestTemplate;

@Component
@RequiredArgsConstructor
public class PagamentoClient {
    private final RestTemplate http;
    @Value("${service.pagamentos.url}") private String url;
    @Value("${service.internal-token}") private String token;

    private HttpHeaders headers() {
        var h = new HttpHeaders();
        h.set("X-Service-Token", token);
        h.setContentType(MediaType.APPLICATION_JSON);
        h.setAccept(java.util.List.of(MediaType.APPLICATION_JSON));
        if (RequestId.current() != null) h.set(RequestId.HEADER, RequestId.current());
        return h;
    }

    /** Cria (ou devolve, se já existir) o pagamento da consulta. Retorna {id, status, ...}. */
    public JsonNode solicitarPagamento(PagamentoRequestDTO request) {
        return http.exchange(url, HttpMethod.POST, new HttpEntity<>(request, headers()), JsonNode.class).getBody();
    }

    /** Cancela/estorna o pagamento da consulta. Retorna {id, status, ...}. */
    public JsonNode cancelar(long consultaId) {
        return http.exchange(url + "/by-appointment/" + consultaId + "/cancel", HttpMethod.POST,
                new HttpEntity<>(headers()), JsonNode.class).getBody();
    }
}
