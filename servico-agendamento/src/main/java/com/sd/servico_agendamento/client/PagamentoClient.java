package com.sd.servico_agendamento.client;
import com.sd.servico_agendamento.dto.PagamentoRequestDTO;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestTemplate;
import org.springframework.http.*;

@Component @RequiredArgsConstructor
public class PagamentoClient {
    private final RestTemplate http;
    @Value("${service.pagamentos.url}") private String url;
    @Value("${service.internal-token}") private String token;
    private HttpHeaders headers() {var h=new HttpHeaders();h.set("X-Service-Token",token);h.setContentType(MediaType.APPLICATION_JSON);return h;}
    public void solicitarPagamento(PagamentoRequestDTO request) {
        http.exchange(url,HttpMethod.POST,new HttpEntity<>(request,headers()),Object.class);
    }
    public void cancelar(long id) {
        http.exchange(url+"/by-appointment/"+id+"/cancel",HttpMethod.POST,new HttpEntity<>(headers()),Object.class);
    }
}
